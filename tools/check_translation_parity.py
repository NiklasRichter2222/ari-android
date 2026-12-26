#!/usr/bin/env python3
"""
Validate that every `app/src/main/res/values-{locale}/strings.xml`
declares the same set of `<string name="...">` keys as the canonical
`values/strings.xml`. Missing keys silently fall back to English at
runtime, producing mixed-language chrome — see
[CONTRIBUTING.md](../CONTRIBUTING.md#ci-lint-no-half-translated-locales)
for the rationale.

Exit codes:
  0 — every locale file has the same key set as canonical
  1 — at least one locale file is missing keys or has stray ones
  2 — script could not parse the input (bad XML, missing files)
"""

from __future__ import annotations

import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

LOCALE_INFO_RE = re.compile(r'LocaleInfo\(\s*(?:code\s*=\s*)?"([a-z]{2,3})"')


def extract_registered_locales(supported_locales_kt: Path) -> set[str]:
    """Return the set of ISO codes registered in `SupportedLocales.entries`."""
    text = supported_locales_kt.read_text(encoding="utf-8")
    codes = set(LOCALE_INFO_RE.findall(text))
    if not codes:
        print(
            f"FAIL: no LocaleInfo entries found in {supported_locales_kt}",
            file=sys.stderr,
        )
        sys.exit(2)
    return codes


def extract_keys(strings_xml: Path) -> set[str]:
    """Return the set of `<string name="...">` keys in `strings_xml`."""
    try:
        tree = ET.parse(strings_xml)
    except ET.ParseError as e:
        print(f"FAIL: {strings_xml}: malformed XML — {e}", file=sys.stderr)
        sys.exit(2)
    root = tree.getroot()
    return {el.get("name") for el in root.findall("string") if el.get("name")}


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    res_dir = repo_root / "app" / "src" / "main" / "res"
    canonical = res_dir / "values" / "strings.xml"

    if not canonical.is_file():
        print(f"FAIL: canonical strings file not found: {canonical}", file=sys.stderr)
        return 2

    canonical_keys = extract_keys(canonical)
    print(f"canonical {canonical.relative_to(repo_root)}: {len(canonical_keys)} keys")

    locale_dirs = sorted(d for d in res_dir.iterdir() if d.name.startswith("values-"))
    failures = 0
    resource_locales: set[str] = set()

    for locale_dir in locale_dirs:
        locale_strings = locale_dir / "strings.xml"
        if not locale_strings.is_file():
            # Locale-specific resource dirs that don't have a strings.xml
            # (e.g. values-night/ for the dark theme) are fine — skip.
            continue
        resource_locales.add(locale_dir.name.removeprefix("values-"))
        locale_keys = extract_keys(locale_strings)
        missing = canonical_keys - locale_keys
        stray = locale_keys - canonical_keys
        rel = locale_strings.relative_to(repo_root)
        if not missing and not stray:
            print(f"OK   {rel}: {len(locale_keys)} keys, parity")
            continue
        failures += 1
        print(f"FAIL {rel}: {len(locale_keys)} keys", file=sys.stderr)
        if missing:
            print(
                f"  missing {len(missing)} key(s) present in canonical:",
                file=sys.stderr,
            )
            for k in sorted(missing):
                print(f"    - {k}", file=sys.stderr)
        if stray:
            print(
                f"  stray {len(stray)} key(s) absent from canonical:",
                file=sys.stderr,
            )
            for k in sorted(stray):
                print(f"    + {k}", file=sys.stderr)

    supported_locales_kt = (
        repo_root / "app" / "src" / "main" / "java" / "dev" / "heyari" / "ari" / "locale" / "SupportedLocales.kt"
    )
    if not supported_locales_kt.is_file():
        print(f"FAIL: SupportedLocales.kt not found: {supported_locales_kt}", file=sys.stderr)
        return 2

    registered_locales = extract_registered_locales(supported_locales_kt) - {"en"}
    missing_res = registered_locales - resource_locales
    unregistered_res = resource_locales - registered_locales
    rel_kt = supported_locales_kt.relative_to(repo_root)
    if not missing_res and not unregistered_res:
        print(
            f"OK   {rel_kt}: {len(registered_locales) + 1} locale(s) "
            f"({', '.join(sorted(registered_locales | {'en'}))}) match values-*/strings.xml"
        )
    else:
        failures += 1
        print(f"FAIL {rel_kt}: out of sync with values-*/strings.xml", file=sys.stderr)
        for code in sorted(missing_res):
            print(
                f"  - '{code}' is registered in SupportedLocales.entries "
                f"but app/src/main/res/values-{code}/strings.xml is missing",
                file=sys.stderr,
            )
        for code in sorted(unregistered_res):
            print(
                f"  + app/src/main/res/values-{code}/strings.xml exists "
                f"but '{code}' is not registered in SupportedLocales.entries",
                file=sys.stderr,
            )

    if failures:
        print(
            f"\n{failures} locale check(s) failed. "
            "See CONTRIBUTING.md for the no-half-translated-locales rule.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
