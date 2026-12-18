"""Track upstream Helium and publish one GitHub Release per version.

Two subcommands sharing a single definition of the release tag:

  check    Resolve the upstream Helium version and decide whether it still needs
           building. Writes UPDATE_NEEDED / PACKAGE_VERSION / RELEASE_TAG.
  publish  Attach the freshly built archive to that version's release, creating
           the release if it does not exist yet.

The build, archive and verify stages run via the prebuilt `portable-builder.exe`
from Piracola/ChromiumPortable, while this script uses only the Python standard
library to preserve this fork's per-version release model and downstream Scoop
asset contract (`Helium_{package_version}.7z` + `.sha256`).

`check` asks GitHub whether the tag's release exists and carries both the
archive and its `.sha256` sidecar instead of regex-matching the newest release's
Markdown body the way the builder's `check` does. With one release per version
the tag *is* the record of what has been published, so a single lookup answers
the question exactly: reworded release notes can no longer make every scheduled
run rebuild, and a lower-numbered upstream hotfix is no longer mistaken for
"already published" because some newer release sits on top.
"""

import argparse
import hashlib
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from string import Formatter
from urllib.parse import quote, urlencode

API_ROOT = "https://api.github.com"
UPLOAD_ROOT = "https://uploads.github.com"
DEFAULT_BUILDER_REPO = "Piracola/ChromiumPortable"
API_ATTEMPTS = 3
UPLOAD_ATTEMPTS = 3
RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})
SEMVER_TAG_RE = re.compile(r"^v\d+\.\d+(?:\.\d+)*$", re.IGNORECASE)

# Fields resolvable before the build runs. The tag must be a pure function of the
# version: one that also depended on {date} or {version} would differ between
# `check` and `publish`, and a rebuild of the same Helium version would land on
# a second tag instead of updating the first.
TAG_FIELDS = ("target", "name", "display_name", "output_dir", "package_version", "arch")

PLACEHOLDER_PATTERNS = {
    "version": r"\d+(?:\.\d+)+",
    "package_version": r"\d+(?:\.\d+)+",
    "date": r"\d{4}-\d{2}-\d{2}",
    "arch": r"[A-Za-z0-9][A-Za-z0-9.-]*",
}

DATED_SUFFIX = re.compile(r"_\d{4}-\d{2}-\d{2}(?=\.[^.]+$)")


class HttpResponse:
    """Minimal HTTP response wrapper over urllib.request."""

    def __init__(self, status_code, body, headers=None):
        self.status_code = status_code
        self._body = body
        self.headers = headers or {}

    @property
    def text(self):
        return self._body.decode("utf-8", errors="replace")

    def json(self):
        return json.loads(self._body.decode("utf-8"))

    def raise_for_status(self):
        if self.status_code >= 400:
            raise HttpError(f"HTTP {self.status_code}: {self.text}", status_code=self.status_code)


class HttpError(RuntimeError):
    def __init__(self, message, status_code=None):
        super().__init__(message)
        self.status_code = status_code


def _retry_delay(attempt, headers=None):
    if headers:
        retry_after = None
        for key, value in headers.items():
            if key.lower() == "retry-after":
                retry_after = value
                break
        if retry_after:
            try:
                seconds = float(retry_after)
                if seconds > 0:
                    return min(seconds, 60.0)
            except ValueError:
                pass
    return float(2 * attempt)


def http_request(
    method,
    url,
    *,
    params=None,
    headers=None,
    json_body=None,
    data=None,
    timeout=60,
    verify_ssl=True,
    attempts=API_ATTEMPTS,
):
    """Issue an HTTP request with retry on transient network/5xx/429 errors."""
    full_url = url
    if params:
        separator = "&" if "?" in full_url else "?"
        full_url = f"{full_url}{separator}{urlencode(params)}"

    request_headers = dict(headers or {})
    body = data
    if json_body is not None:
        body = json.dumps(json_body).encode("utf-8")
        request_headers.setdefault("Content-Type", "application/json")

    ssl_context = None if verify_ssl else ssl._create_unverified_context()
    last_error = None

    for attempt in range(1, max(1, attempts) + 1):
        req = urllib.request.Request(
            full_url,
            data=body,
            headers=request_headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ssl_context) as resp:
                return HttpResponse(resp.status, resp.read(), dict(resp.headers.items()))
        except urllib.error.HTTPError as exc:
            try:
                err_body = exc.read()
                err_headers = dict(exc.headers.items()) if exc.headers else {}
            finally:
                exc.close()
            response = HttpResponse(exc.code, err_body, err_headers)
            if exc.code in RETRYABLE_STATUS_CODES and attempt < attempts:
                delay = _retry_delay(attempt, err_headers)
                print(
                    f"[WARN] {method} {full_url} returned HTTP {exc.code} "
                    f"(attempt {attempt}/{attempts}); retrying in {delay:.0f}s."
                )
                time.sleep(delay)
                continue
            return response
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = exc
            if attempt < attempts:
                delay = _retry_delay(attempt)
                print(
                    f"[WARN] {method} {full_url} failed ({exc}) "
                    f"(attempt {attempt}/{attempts}); retrying in {delay:.0f}s."
                )
                time.sleep(delay)
                continue
            raise HttpError(f"{method} {full_url} failed after {attempts} attempts: {exc}") from exc

    raise HttpError(f"{method} {full_url} failed: {last_error}")


def configure_stdout():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def load_config(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def get_target(config, target_name):
    targets = config.get("targets", {})
    if target_name not in targets:
        raise SystemExit(f"Target '{target_name}' not found in configuration.")
    target = dict(targets[target_name])
    target.setdefault("target", target_name)
    return target


def sha256_file(path):
    hasher = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def human_size(size):
    if size is None or size == "":
        return ""
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024.0 or unit == "GB":
            if unit == "B":
                return f"{value:.0f} {unit}"
            return f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{value:.1f} GB"


def _parse_version(version):
    if not version:
        return None
    parts = str(version).strip().split(".")
    if not parts or any(not part.isdigit() for part in parts):
        return None
    return [int(part) for part in parts]


def compare_versions(v1, v2):
    p1 = _parse_version(v1)
    p2 = _parse_version(v2)
    if p1 is None or p2 is None:
        return 0
    length = max(len(p1), len(p2))
    p1 += [0] * (length - len(p1))
    p2 += [0] * (length - len(p2))
    if p1 > p2:
        return 1
    if p1 < p2:
        return -1
    return 0


def is_upgrade(new_version, old_version):
    return compare_versions(new_version, old_version) > 0


def build_run_url():
    repo = os.getenv("GITHUB_REPOSITORY", "")
    run_id = os.getenv("GITHUB_RUN_ID", "")
    if not repo or not run_id:
        return ""
    server = os.getenv("GITHUB_SERVER_URL") or "https://github.com"
    return f"{server.rstrip('/')}/{repo}/actions/runs/{run_id}"


def _format_env_line(key, value):
    text = str(value)
    if "\n" in text:
        delimiter = "PORTABLE_BUILDER_EOF"
        return f"{key}<<{delimiter}\n{text}\n{delimiter}\n"
    return f"{key}={text}\n"


def write_env(values):
    normalized = {str(key): str(value) for key, value in values.items()}
    lines = [_format_env_line(key, value) for key, value in normalized.items()]

    env_path = os.getenv("GITHUB_ENV")
    output_path = os.getenv("GITHUB_OUTPUT")

    if env_path:
        with Path(env_path).open("a", encoding="utf-8", newline="\n") as handle:
            handle.writelines(lines)

    if output_path:
        env_json = json.dumps(normalized, ensure_ascii=False, separators=(",", ":"))
        with Path(output_path).open("a", encoding="utf-8", newline="\n") as handle:
            handle.writelines(lines)
            handle.write(_format_env_line("env_json", env_json))

    if not env_path and not output_path:
        for line in lines:
            print(line, end="")


def format_value(template, context):
    return str(template).format(**context)


def build_context(target, version="", date=None, package_version=None):
    resolved_version = "" if version is None else str(version)
    resolved_package_version = (
        resolved_version if package_version is None else str(package_version)
    )
    resolved_date = (
        datetime.now().strftime("%Y-%m-%d") if date is None else str(date)
    )
    name = target.get("name") or target.get("display_name") or ""
    display_name = target.get("display_name") or target.get("name") or ""
    output_dir = target.get("output_dir") or target.get("name") or "Browser"
    raw_size = os.getenv("ARCHIVE_SIZE", "")
    parsed_size = None
    if raw_size:
        try:
            parsed_size = float(raw_size)
        except ValueError:
            parsed_size = None

    return {
        "target": target.get("target", ""),
        "name": name,
        "display_name": display_name,
        "output_dir": output_dir,
        "version": resolved_version,
        "package_version": resolved_package_version,
        "date": resolved_date,
        "arch": target.get("architecture") or "x64",
        "archive": os.getenv("ARCHIVE_NAME", ""),
        "sha256": os.getenv("ARCHIVE_SHA256", ""),
        "size": human_size(parsed_size),
        "chrome_plus_version": os.getenv("CHROME_PLUS_VERSION", ""),
        "run_url": build_run_url(),
    }


def archive_name_regex(target):
    template = target.get("archive_name") or "{display_name}_Portable_{version}_{date}.7z"
    static_context = {
        "target": target.get("target", ""),
        "name": target.get("name") or target.get("display_name") or "",
        "display_name": target.get("display_name") or target.get("name") or "",
        "output_dir": target.get("output_dir") or target.get("name") or "Browser",
        "arch": target.get("architecture") or "x64",
    }
    parts = ["^"]
    for literal, field_name, _, _ in Formatter().parse(str(template)):
        if literal:
            parts.append(re.escape(literal))
        if not field_name:
            continue
        if field_name in PLACEHOLDER_PATTERNS:
            parts.append(PLACEHOLDER_PATTERNS[field_name])
        elif field_name in static_context:
            parts.append(re.escape(str(static_context[field_name])))
        else:
            parts.append(r"[^/]+?")
    parts.append("$")
    return re.compile("".join(parts), re.IGNORECASE)


def expected_hex_digest(value):
    if not value:
        return None
    text = str(value).strip()
    if not text:
        return None
    if ":" in text:
        _, hex_part = text.split(":", 1)
        hex_part = hex_part.strip().lower()
        return hex_part or None
    return text.lower()


def _pick_github_release(releases, channel):
    published = [release for release in releases if not release.get("draft", False)]
    if channel == "latest":
        if not published:
            raise SystemExit("No releases found in repository.")
        return published[0]
    if channel in ("stable", "prerelease"):
        want_prerelease = channel == "prerelease"
        for release in published:
            if bool(release.get("prerelease", False)) == want_prerelease:
                return release
        raise SystemExit(f"No {channel} release found in repository.")
    raise SystemExit(
        f"github_release channel '{channel}' is not configured. Use stable, prerelease, or latest."
    )


def _pick_github_asset(release, pattern):
    anchored = re.compile(f"^(?:{pattern})$")
    for asset in release.get("assets") or []:
        name = asset.get("name") or ""
        match = anchored.match(name)
        if match and asset.get("browser_download_url"):
            asset_version = match.groupdict().get("version") or ""
            return asset_version, asset
    tag = release.get("tag_name") or "?"
    raise SystemExit(f"No asset matching '{pattern}' found in release {tag}.")


def get_version_info(target, workdir=None):
    del workdir  # kept for signature clarity; github_release needs no local files
    provider = target.get("provider") or {}
    provider_type = provider.get("type")
    if provider_type != "github_release":
        raise SystemExit(
            f"Unsupported provider type {provider_type!r}; scripts/release.py supports 'github_release'."
        )

    repo = provider.get("repo") or ""
    if not repo:
        raise SystemExit("github_release provider requires 'repo'.")
    pattern = provider.get("asset_pattern") or ""
    if not pattern:
        raise SystemExit("github_release provider requires 'asset_pattern'.")

    channel = provider.get("channel") or "stable"
    version_source = provider.get("version_source") or "tag"
    require_digest = provider.get("require_digest", True)
    verify_ssl = provider.get("verify_ssl", True)

    if channel == "latest":
        url = f"{API_ROOT}/repos/{repo}/releases/latest"
        params = None
    else:
        url = f"{API_ROOT}/repos/{repo}/releases"
        params = {"per_page": 20}

    response = http_request(
        "GET",
        url,
        params=params,
        headers=api_headers(require_token=False),
        verify_ssl=verify_ssl,
        timeout=60,
    )
    response.raise_for_status()
    payload = response.json()
    releases = [payload] if channel == "latest" else payload

    release = _pick_github_release(releases, channel)
    asset_version, asset = _pick_github_asset(release, pattern)

    digest = expected_hex_digest(asset.get("digest"))
    if require_digest and not digest:
        asset_name = asset.get("name") or "?"
        raise SystemExit(
            f"Release asset {asset_name} has no digest; refusing to publish an unverifiable download."
        )

    tag_version = (release.get("tag_name") or "").lstrip("v")
    if version_source == "asset":
        if not asset_version:
            asset_name = asset.get("name") or "?"
            raise SystemExit(
                f"Asset '{asset_name}' captured no version group; "
                "version_source=asset requires a (?P<version>...) group."
            )
        version = asset_version
    elif tag_version:
        version = tag_version
    elif asset_version:
        version = asset_version
    else:
        raise SystemExit("Neither the release tag nor the asset name yielded a version.")

    file_name = provider.get("file_name") or asset.get("name") or "browser-installer.zip"
    return {
        "version": version,
        "url": asset.get("browser_download_url") or "",
        "file_name": file_name,
        "sha256": digest,
        "size": asset.get("size"),
        "verify_ssl": verify_ssl,
    }


def api_headers(require_token=True):
    token = os.getenv("GITHUB_TOKEN")
    if require_token and not token:
        raise SystemExit("GITHUB_TOKEN is not set.")

    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "Helium_Portable release script",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def require_repo():
    repo = os.getenv("GITHUB_REPOSITORY")
    if not repo:
        raise SystemExit("GITHUB_REPOSITORY is not set; publishing must run inside GitHub Actions.")
    return repo


def template_fields(*templates):
    fields = set()
    for template in templates:
        for _, field_name, _, _ in Formatter().parse(str(template)):
            if field_name:
                fields.add(field_name)
    return fields


def render_tag(target, package_version):
    context = {
        "target": target.get("target", ""),
        "name": target.get("name", target.get("display_name", "")),
        "display_name": target.get("display_name", target.get("name", "")),
        "output_dir": target.get("output_dir", target.get("name", "Browser")),
        "package_version": package_version,
        "arch": target.get("architecture", "x64"),
    }
    template = target.get("release", {}).get("tag", "v{package_version}")
    unknown = template_fields(template) - set(TAG_FIELDS)
    if unknown:
        allowed = ", ".join("{%s}" % name for name in TAG_FIELDS)
        raise SystemExit(
            f"release.tag template {template!r} uses {sorted(unknown)}, which is unknown at check "
            f"time and would let check and publish disagree. Allowed fields: {allowed}."
        )
    return format_value(template, context)


def get_release_by_tag(repo, tag):
    response = http_request(
        "GET",
        f"{API_ROOT}/repos/{repo}/releases/tags/{quote(tag, safe='')}",
        headers=api_headers(require_token=False),
        timeout=60,
    )
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.json()


def find_draft_by_tag(repo, tag):
    """Drafts keep their tag_name but stay invisible to /releases/tags.

    Without this lookup an upload that died mid-flight would leave a draft behind
    and the next run would stack a second one on the same tag.
    """
    page = 1
    while True:
        response = http_request(
            "GET",
            f"{API_ROOT}/repos/{repo}/releases",
            params={"per_page": 100, "page": page},
            headers=api_headers(),
            timeout=60,
        )
        response.raise_for_status()
        items = response.json()
        for item in items:
            if item.get("draft") and item.get("tag_name") == tag:
                return item
        if len(items) < 100:
            return None
        page += 1


def matching_asset_names(release, pattern):
    return [
        asset.get("name", "")
        for asset in (release or {}).get("assets", [])
        if pattern.fullmatch(asset.get("name", ""))
    ]


def has_sidecar_asset(release, archive_name):
    sidecar_name = f"{archive_name}.sha256"
    return any(
        asset.get("name", "") == sidecar_name
        for asset in (release or {}).get("assets", [])
    )


def get_release(repo, release_id):
    """Fetch by id, which — unlike the tag lookup — also works for drafts."""
    response = http_request(
        "GET",
        f"{API_ROOT}/repos/{repo}/releases/{release_id}",
        headers=api_headers(),
        timeout=60,
    )
    response.raise_for_status()
    return response.json()


def delete_asset(repo, asset_id):
    response = http_request(
        "DELETE",
        f"{API_ROOT}/repos/{repo}/releases/assets/{asset_id}",
        headers=api_headers(),
        timeout=60,
    )
    if response.status_code not in (204, 404):
        raise SystemExit(f"Failed to delete asset {asset_id}: {response.status_code} {response.text}")


def patch_release(repo, release_id, payload):
    response = http_request(
        "PATCH",
        f"{API_ROOT}/repos/{repo}/releases/{release_id}",
        headers=api_headers(),
        json_body=payload,
        timeout=60,
    )
    response.raise_for_status()
    return response.json()


def create_draft_release(repo, tag, title, body):
    payload = {
        "tag_name": tag,
        "name": title,
        "body": body,
        "draft": True,
        "prerelease": False,
    }
    # Pin the tag to the commit that produced this build rather than whatever
    # happens to be on the default branch when the tag is finally created.
    commitish = os.getenv("GITHUB_SHA")
    if commitish:
        payload["target_commitish"] = commitish

    response = http_request(
        "POST",
        f"{API_ROOT}/repos/{repo}/releases",
        headers=api_headers(),
        json_body=payload,
        timeout=60,
    )
    response.raise_for_status()
    return response.json()


def discard_asset_named(repo, release_id, name):
    """Drop a same-named asset, whatever state the release is in."""
    for asset in get_release(repo, release_id).get("assets", []):
        if asset.get("name") == name:
            delete_asset(repo, asset["id"])


def upload_asset(repo, release, path):
    # GitHub rejects a duplicate asset name, so a rebuild of the same version has
    # to drop the previous copy first.
    for asset in release.get("assets", []):
        if asset.get("name") == path.name:
            print(f"[INFO] Replacing existing asset: {path.name}")
            delete_asset(repo, asset["id"])

    url = f"{UPLOAD_ROOT}/repos/{repo}/releases/{release['id']}/assets?name={quote(path.name, safe='')}"
    file_size = path.stat().st_size
    headers = {
        **api_headers(),
        "Content-Type": "application/octet-stream",
        "Content-Length": str(file_size),
    }
    failure = None

    for attempt in range(1, UPLOAD_ATTEMPTS + 1):
        try:
            with path.open("rb") as file:
                response = http_request(
                    "POST",
                    url,
                    data=file,
                    headers=headers,
                    timeout=1800,
                    attempts=1,
                )
            if response.status_code in (200, 201):
                print(f"[INFO] Uploaded {path.name} on attempt {attempt}.")
                return response.json()
            failure = f"{response.status_code} {response.text}"
        except HttpError as exc:
            failure = str(exc)

        if attempt < UPLOAD_ATTEMPTS:
            delay = 5 * attempt
            print(f"[WARN] Upload attempt {attempt} failed ({failure}); retrying in {delay}s.")
            time.sleep(delay)
            # A timed-out upload can still have landed server-side; clear it so the
            # retry does not collide with a half-written copy of itself.
            discard_asset_named(repo, release["id"], path.name)

    raise SystemExit(f"Failed to upload {path.name} after {UPLOAD_ATTEMPTS} attempts: {failure}")


def write_sha256_sidecar(archive):
    """Emit `<hash>  <filename>`, the format `sha256sum -c` expects.

    Scoop's autoupdate matches exactly this with a built-in regex, so a manifest
    only needs `"hash": {"url": "$url.sha256"}` — no custom pattern, and the
    bucket's excavator never has to download the archive just to learn its digest.
    """
    digest = sha256_file(archive)
    recorded = (os.getenv("ARCHIVE_SHA256") or "").lower()
    if recorded and recorded != digest:
        raise SystemExit(
            f"{archive.name} hashes to {digest} but the archive stage recorded {recorded}; "
            "the release notes and the sidecar would contradict each other."
        )

    path = archive.with_name(archive.name + ".sha256")
    # newline="\n": on Windows the default text mode emits CRLF, and `sha256sum -c`
    # then looks for a file whose name ends in a carriage return.
    path.write_text(f"{digest}  {archive.name}\n", encoding="ascii", newline="\n")
    return path


def is_superseded_asset(name, pattern):
    """Whether `name` is an archive this target produced, under any naming it has used.

    The archive used to be `Helium_<version>_<date>.7z`; the date was dropped so a
    Scoop manifest could derive the URL from the version alone. Stripping a dated
    suffix before matching keeps those older files sweepable — otherwise they would
    sit in their releases forever, since the current pattern no longer matches them.
    Names that only look dated (`Helium_Preview_...`) still fail the version-shaped
    pattern underneath, so unrelated assets are left alone.
    """
    base = name[: -len(".sha256")] if name.endswith(".sha256") else name
    return bool(pattern.fullmatch(base) or pattern.fullmatch(DATED_SUFFIX.sub("", base)))


def prune_superseded_assets(repo, release, pattern, keep_names):
    for asset in release.get("assets", []):
        name = asset.get("name", "")
        if name not in keep_names and is_superseded_asset(name, pattern):
            print(f"[INFO] Removing superseded asset: {name}")
            delete_asset(repo, asset["id"])


def should_take_latest(repo, package_version):
    """Keep a rebuild of an older version from stealing the `latest` badge."""
    response = http_request(
        "GET",
        f"{API_ROOT}/repos/{repo}/releases/latest",
        headers=api_headers(require_token=False),
        timeout=60,
    )
    if response.status_code == 404:
        return True
    response.raise_for_status()

    current = str(response.json().get("tag_name", "")).lstrip("vV")
    return not current or not is_upgrade(current, package_version)


def find_archive(workdir, target, pattern):
    asset_path = os.getenv("ASSET_PATH")
    if asset_path:
        path = Path(asset_path)
        if not path.is_absolute():
            path = workdir / path
        if not path.exists():
            raise SystemExit(f"ASSET_PATH does not exist: {path}")
        return path

    assets_dir = workdir / "build" / "assets"
    matches = [path for path in assets_dir.glob("*.7z") if pattern.fullmatch(path.name)]
    if not matches:
        raise SystemExit(
            f"No archive matching {target.get('archive_name')!r} found in {assets_dir}; "
            "run the archive stage first."
        )
    return max(matches, key=lambda path: path.stat().st_mtime)


def get_latest_engine_tag(builder_repo):
    """Return the highest versioned release tag (e.g. 'v2.6') from builder_repo.

    Ignores drafts, prereleases, and rolling major tags like 'v2' so pinned
    minor/patch tags can be compared cleanly.
    """
    response = http_request(
        "GET",
        f"{API_ROOT}/repos/{builder_repo}/releases",
        params={"per_page": 20},
        headers=api_headers(require_token=False),
        timeout=30,
    )
    response.raise_for_status()
    best_tag = None
    best_ver = None
    for item in response.json():
        if item.get("draft") or item.get("prerelease"):
            continue
        tag = str(item.get("tag_name") or "").strip()
        if not SEMVER_TAG_RE.match(tag):
            continue
        ver = tag.lstrip("vV")
        if best_ver is None or is_upgrade(ver, best_ver):
            best_tag = tag
            best_ver = ver
    return best_tag


def check_engine_update(builder_ref, builder_repo=DEFAULT_BUILDER_REPO):
    """Best-effort check for a newer pinned ChromiumPortable engine or Chrome++ release.

    Never fails the main Helium check if the upstream lookup hits a transient error.
    """
    pinned = (builder_ref or "").strip()
    if not pinned:
        return {}

    result = {"ENGINE_PINNED": pinned}
    try:
        latest_tag = get_latest_engine_tag(builder_repo)
    except (HttpError, KeyError, ValueError) as exc:
        print(f"[WARN] Could not check latest {builder_repo} engine release: {exc}")
        return result

    if not latest_tag:
        return result

    result["ENGINE_LATEST"] = latest_tag
    pinned_ver = pinned.lstrip("vV")
    latest_ver = latest_tag.lstrip("vV")
    update_available = bool(
        SEMVER_TAG_RE.match(pinned) and is_upgrade(latest_ver, pinned_ver)
    )
    result["ENGINE_UPDATE_AVAILABLE"] = str(update_available).lower()
    if update_available:
        print(
            f"[NOTICE] Newer {builder_repo} engine available: {latest_tag} "
            f"(pinned: {pinned}). Review release notes before bumping BUILDER_REF."
        )
    else:
        print(f"[INFO] Engine {builder_repo} pinned={pinned}, latest={latest_tag}")
    return result


def command_check(target, workdir):
    package = get_version_info(target, workdir)
    package_version = package["version"]
    tag = render_tag(target, package_version)
    pattern = archive_name_regex(target)

    repo = os.getenv("GITHUB_REPOSITORY")
    if repo:
        release = get_release_by_tag(repo, tag)
    else:
        release = None
        print("[INFO] GITHUB_REPOSITORY is not set; assuming a local run with nothing published.")

    published_assets = matching_asset_names(release, pattern)
    complete_assets = [name for name in published_assets if has_sidecar_asset(release, name)]

    if os.getenv("GITHUB_EVENT_NAME") == "workflow_dispatch":
        update_needed, reason = True, "manual dispatch forces a rebuild"
    elif release is None:
        update_needed, reason = True, f"no published release for {tag}"
    elif not published_assets:
        update_needed, reason = True, f"{tag} exists but carries no matching archive"
    elif not complete_assets:
        update_needed, reason = (
            True,
            f"{tag} exists with {published_assets[0]} but is missing {published_assets[0]}.sha256",
        )
    else:
        update_needed, reason = False, f"{tag} is already published as {complete_assets[0]}"

    print(f"[INFO] Upstream Helium version: {package_version}")
    print(f"[INFO] Release tag: {tag}")
    print(f"[INFO] update_needed={str(update_needed).lower()} ({reason})")

    env_values = {
        "UPDATE_NEEDED": str(update_needed).lower(),
        "UPSTREAM_VERSION": package_version,
        "PACKAGE_VERSION": package_version,
        "RELEASE_TAG": tag,
    }
    builder_ref = os.getenv("BUILDER_REF", "")
    builder_repo = os.getenv("BUILDER_REPO", DEFAULT_BUILDER_REPO)
    if builder_ref:
        env_values.update(check_engine_update(builder_ref, builder_repo))

    write_env(env_values)


def command_publish(target, workdir):
    repo = require_repo()
    api_headers()

    package_version = os.getenv("PACKAGE_VERSION") or os.getenv("UPSTREAM_VERSION")
    if not package_version:
        raise SystemExit("PACKAGE_VERSION/UPSTREAM_VERSION is not set; run the build stage first.")

    built_version = os.getenv("BUILT_VERSION") or os.getenv("BROWSER_VERSION") or ""
    build_date = os.getenv("BUILD_DATE") or datetime.now().strftime("%Y-%m-%d")

    release_config = target.get("release", {})
    title_template = release_config.get("title", "{display_name} {package_version}")
    body_template = release_config.get("body", "")

    if "version" in template_fields(title_template, body_template) and not built_version:
        raise SystemExit(
            "Release templates reference {version} but BUILT_VERSION is unset; "
            "run the build stage first, or switch the template to {package_version}."
        )

    context = build_context(
        target,
        version=built_version,
        date=build_date,
        package_version=package_version,
    )
    tag = render_tag(target, package_version)
    title = format_value(title_template, context)
    body = format_value(body_template, context)

    pattern = archive_name_regex(target)
    archive = find_archive(workdir, target, pattern)
    sidecar = write_sha256_sidecar(archive)

    print(f"[INFO] Publishing {tag} ({title})")
    print(f"[INFO] Archive: {archive.name} ({archive.stat().st_size} bytes)")

    release = get_release_by_tag(repo, tag) or find_draft_by_tag(repo, tag)
    if release:
        state = "draft" if release.get("draft") else "published"
        print(f"[INFO] Reusing the existing {state} release for {tag}.")
        release = patch_release(repo, release["id"], {"name": title, "body": body})
    else:
        # Publish only once the archive is attached, so the tag never points at a
        # release users can see but cannot download from.
        release = create_draft_release(repo, tag, title, body)
        print(f"[INFO] Created draft release {tag}.")

    upload_asset(repo, release, archive)
    upload_asset(repo, release, sidecar)
    prune_superseded_assets(repo, release, pattern, {archive.name, sidecar.name})

    if release.get("draft"):
        take_latest = should_take_latest(repo, package_version)
        payload = {
            "draft": False,
            # GitHub defaults `make_latest` to "true" when publishing a draft;
            # pass "false" explicitly so an older release never steals `latest`.
            "make_latest": "true" if take_latest else "false",
        }
        if not take_latest:
            print("[INFO] A newer release already exists; leaving the latest badge alone.")
        patch_release(repo, release["id"], payload)

    print(f"[INFO] Published {tag} with {archive.name} and {sidecar.name}.")


def main():
    configure_stdout()

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", default="browser.json")
    parser.add_argument("--target", default="helium_stable")
    parser.add_argument("--workdir", default=".")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("check", help="Decide whether the upstream version still needs building")
    subparsers.add_parser("publish", help="Publish the built archive as this version's release")

    args = parser.parse_args()
    workdir = Path(args.workdir).resolve()
    target = get_target(load_config(workdir / args.config), args.target)

    if args.command == "check":
        command_check(target, workdir)
    else:
        command_publish(target, workdir)


if __name__ == "__main__":
    sys.exit(main())
