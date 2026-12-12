# CLAUDE.md

## Project overview

This repository is a Home Assistant custom integration for locally polled HNAP devices. The integration code lives in `custom_components/hnap_device`; `hnap` is the protocol client dependency declared in `manifest.json`.

The config flow in `config_flow.py` creates devices through the async `hnap.DeviceFactory`, validates credentials, identifies devices by MAC address, and records supported platforms in the config entry. `device.py` injects Home Assistant Core's shared aiohttp session into each factory call. `__init__.py` creates the device and `HNapCoordinator`, stores shared objects in `entry.runtime_data`, then forwards setup to those platforms. The coordinator polls every 30 seconds; after a poll failure it retries the read once on the same device; re-authentication after the device rejects a stale session is handled inside `hnap`. For sirens the coordinator polls `Siren.get_settings()` (one request: sounding state plus configured defaults, stored as `siren_settings`); `siren.py` uses those defaults and supported sounds when a turn-on leaves options unset. For water detectors (DCH-S160, experimental) it polls `Water.is_active()`, which raises on an unexpected answer so the moisture sensor turns unavailable instead of reading dry. For cameras it polls `GetDeviceSettings` to check reachability; `camera.py` fetches snapshots from `/image/jpeg.cgi` with Home Assistant's shared session and HTTP basic auth, and returns `Camera.stream_url` (RTSP) as the stream source. Entities in `binary_sensor.py` and `siren.py` read coordinator data and await device operations directly. `button.py` provides a reboot button, enabled when the device reports a `Reboot` action (detected in the config flow, and for older entries at setup). `entity.py`'s `build_device_info()` builds the device-registry entry once at setup (model, firmware/hardware version, serial number when not a placeholder, configuration URL); its MAC `connections` entry is the address the device uses on the network, which lets Home Assistant merge it with devices from nmap, DHCP or router integrations, so keep it. `diagnostics.py` returns the raw device settings and last poll with credentials, host, MAC and device name redacted.

DHCP discovery confirms a candidate with an unauthenticated `GetDeviceSettings`; it accepts a `GetDeviceSettingsResponse` or a `LoginResponse` challenge (DCS-935L). Use `python -m hnap.inspect` from the `hnap` library to collect data for a new device type.

The integration also registers a device-targeted `hnap_device.call` service in `__init__.py`; keep its behavior and UI description in sync with `services.yaml`.

## Development commands

Use Python 3.14.2 or later; `.python-version` pins 3.14.2. `hacs.json` requires Home Assistant 2026.12.0 or later (the coordinator uses `UpdateFailedUnreachable`), which itself requires Python 3.14.2, so no compatibility code for older Home Assistant or Python releases is needed. `uv sync` installs the project’s development dependency group, including Home Assistant and pre-commit, plus `numpy` and `pyturbojpeg`, which Home Assistant's camera and stream components import (a real Home Assistant installs them itself).

- Run configured lint/format and file checks: `uv run pre-commit run --all-files`
- Run hooks on changed files: `uv run pre-commit run --files custom_components/hnap_device/<file>`
- Run an individual hook on changed files, for example: `uv run pre-commit run black --files custom_components/hnap_device/<file>` (also available: `isort`, `pyupgrade`, `check-json`, and other hooks in `.pre-commit-config.yaml`)

Run the focused unit suite with `uv run python -m unittest discover -s tests -v`. CI (`.github/workflows/ci.yml`, job `Test`) runs this suite on every pull request and push to `main`; separate workflows run Home Assistant `hassfest` and HACS validation. The `main` ruleset requires `Test` to pass, and Renovate automerges green patch/minor updates.

## Repository conventions

- Use `hnap`'s async-only API directly; do not add executor jobs or synchronous compatibility code. Inject Home Assistant Core's shared aiohttp session with `homeassistant.helpers.aiohttp_client.async_get_clientsession(hass)` and never close that shared session.
- Share device/session state through typed `HNapConfigEntry.runtime_data`; have entities consume coordinator data rather than independently polling.
- When adding a device capability, update the config-flow platform detection and add the corresponding platform setup/entity implementation. Keep platform and entity identity consistent with existing entry-ID/platform unique IDs.
- Keep user-facing config-flow text in `strings.json` and translated files under `translations/`; keep service fields and targeting documented in `services.yaml`.
- Keep the README overview focused on the project and supported devices. Put technical behavior, usage details, and troubleshooting guidance in dedicated sections rather than the introduction.
- Brand images live in `custom_components/hnap_device/brand/` (Home Assistant 2026.3+ reads them there; they take precedence over home-assistant/brands): `icon.png` 256 px and `icon@2x.png` 512 px square, `logo.png`/`logo@2x.png` keeping the aspect ratio, each with a `dark_` variant (white ink) for dark themes; transparent, trimmed PNGs. `manifest.json` `categories` lists at most three Home Assistant categories, primary first; hassfest and the HACS Action validate them.
- The integration manifest controls its external `hnap` dependency and Home Assistant integration metadata; update its version consistently with the project/release version when preparing a release.
- Releases are made by pushing a `v*` tag (e.g. `v2026.12.0`; versions follow Home Assistant style `YYYY.MM.N`). `.github/workflows/release.yml` fails unless the tag (minus `v`) equals both `pyproject.toml` `[project].version` and `manifest.json` `version`, then creates the GitHub release with generated notes.
- Every entry in `[dependency-groups]` keeps a lower bound and a cap below the next major (e.g. `pre-commit>=4.7,<5`), or an exact pin. Renovate only tracks bounded dependencies, and the cap keeps automerged lock-file maintenance from pulling in a new major; majors arrive as separate PRs for review. Relock with `uvx --from uv@latest uv lock`.
- Do not sign commits or add attribution trailers: do not enable or request GPG/SSH commit signing, add `Signed-off-by` or `Co-authored-by` trailers, or use `--signoff`.
