#!/usr/bin/env python3
"""
Pure-stdlib offline verifier for Atlas3DSS/music-of-earth-bioacoustic-atlas.
Checks:
  1. All 8 pinned 44.1 kHz mono WAVs exist and match results/source_pins.json SHA-256.
  2. results/music_of_earth_results.json invariants (MOE-T1..T5, Toggle-OFF = 0.0,
     certifies_zero_unknowns = false, honest Nightingale rumble-scrubbed ker = 5.67%).
  3. Public hygiene check (zero forbidden internal tokens or local user paths).
  4. Optional --strict-sums full SHA256SUMS.txt audit.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import wave
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
FORBIDDEN_SUBSTRINGS = [
    "walk the dogs",
    "4 dogs",
    "dog-1",
    "dog-2",
    "dog-3",
    "dog-4",
    "monkeyism",
    "/home/",
    "/users/",
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def check_hygiene() -> None:
    text_exts = {".md", ".py", ".json", ".html", ".txt", ".css", ".js"}
    for p in sorted(REPO_ROOT.rglob("*")):
        if not p.is_file() or ".git" in p.parts:
            continue
        if p.name == "verify_music_of_earth.py":
            continue
        if p.suffix.lower() not in text_exts:
            continue
        low = p.read_text(encoding="utf-8", errors="replace").lower()
        for bad in FORBIDDEN_SUBSTRINGS:
            if bad in low:
                raise AssertionError(f"Forbidden substring {bad!r} found in {p.relative_to(REPO_ROOT)}")


def check_strict_sums() -> int:
    sums_path = REPO_ROOT / "SHA256SUMS.txt"
    if not sums_path.exists():
        raise AssertionError("SHA256SUMS.txt missing")
    lines = [ln.strip() for ln in sums_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if not lines:
        raise AssertionError("SHA256SUMS.txt is empty")
    for ln in lines:
        expected, rel = ln.split("  ", 1)
        target = REPO_ROOT / rel
        if not target.exists():
            raise AssertionError(f"Missing hashed file: {rel}")
        actual = sha256_file(target)
        if actual != expected:
            raise AssertionError(f"SHA mismatch for {rel}: {actual} != {expected}")
    return len(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict-sums", action="store_true")
    args = ap.parse_args()

    pins = json.loads((REPO_ROOT / "results" / "source_pins.json").read_text(encoding="utf-8"))
    res = json.loads((REPO_ROOT / "results" / "music_of_earth_results.json").read_text(encoding="utf-8"))

    assert res["schema_version"] == "music_of_earth_bioacoustic_atlas/v1"
    assert res["certifies_zero_unknowns"] is False
    assert res["toggle_off_max_abs_err"] == 0.0

    # Verify all 8 real WAV files
    assert len(pins) == 8
    assert len(res["clips"]) == 8
    for pin, clip in zip(pins, res["clips"]):
        wav_path = REPO_ROOT / pin["wav_file"]
        assert wav_path.exists(), f"Missing {wav_path}"
        actual_sha = sha256_file(wav_path)
        assert actual_sha == pin["wav_sha256"] == clip["wav_sha256"], f"WAV SHA mismatch: {pin['slug']}"
        with wave.open(str(wav_path), "rb") as wf:
            assert wf.getframerate() == 44100
            assert wf.getnchannels() == 1
            assert wf.getsampwidth() == 2
            dur = wf.getnframes() / wf.getframerate()
            assert 5.0 <= dur <= 6.0, f"Unexpected duration {dur} for {pin['slug']}"

    # MOE-T1 invariants
    t1 = res["moe_t1_acoustic_niche"]
    assert t1["n_recordings"] == 8 and t1["n_pairs"] == 28
    assert t1["off_diagonal_spectral_cosine_median"] < 0.10
    assert t1["pairs_below_0_20_overlap"] >= 20

    # MOE-T2 invariants (including honest sub-80 Hz Nightingale rumble scrub)
    t2 = res["moe_t2_flat_frontend_erasure"]
    assert t2["max_speech_ker_erased_pct"] > 90.0
    assert len(t2["clips_losing_over_25pct_in_speech_band"]) >= 4
    by_slug = {c["slug"]: c for c in res["clips"]}
    assert by_slug["08_sperm_whale_clicks"]["speech_band_ker_erased_pct"] > 94.0
    assert by_slug["04_hermit_thrush"]["speech_band_ker_erased_pct"] > 80.0
    assert by_slug["03_humpback_whale"]["speech_band_ker_erased_pct"] > 48.0
    assert by_slug["02_cicada_orni"]["speech_band_ker_erased_pct"] > 24.0
    assert by_slug["07_nightingale"]["sub80hz_field_rumble_pct"] > 75.0
    assert by_slug["07_nightingale"]["speech_band_ker_erased_pct"] < 10.0

    # MOE-T3 invariants (bioluminescence + polarization ker(Pi_RGB))
    t3 = res["moe_t3_biophotonic_and_polarization"]
    assert t3["pelagic_bioluminescent_fraction_pct"] == 76.0
    assert t3["spectral_overlaps"]["deepsea_475nm_vs_malacosteus_705nm"] < 0.001
    assert t3["spectral_overlaps"]["alan_led_streetlight_vs_firefly_562nm"] > 0.70
    assert t3["firefly_temporal_flash_orthogonality"]["photuris_mimic_vs_pyralis_female_reply_cosine"] == 1.0
    assert t3["polarization_ker_pi_rgb"]["cuttlefish_linear_stokes_captured_by_rgb_pct"] == 0.0
    assert t3["polarization_ker_pi_rgb"]["stomatopod_circular_stokes_captured_by_rgb_pct"] == 0.0

    # MOE-T4 invariants (deep-time orphan chart Shannon DPI bound)
    t4 = res["moe_t4_deep_time_orphan_charts"]
    assert t4["zero_receiver_unarchived_mutual_info_bits"] == 0.0
    assert abs(t4["zero_receiver_unarchived_map_error_rate"] - 0.9375) < 1e-6
    assert t4["zero_receiver_paired_archive_map_error_rate"] < 0.05
    assert len(t4["case_studies"]) >= 4

    # MOE-T5 invariants (7 calls to action + 3 stewardship regimes + CARE/AIATSIS/ICIP)
    t5 = res["moe_t5_calls_to_action_and_sovereignty"]
    assert t5["n_groups"] == 7 and len(t5["groups"]) == 7
    assert len(t5["stewardship_regimes"]) == 3
    assert {"CARE", "OCAP", "AIATSIS", "ICIP"} <= set(t5["sovereignty_frameworks"])

    # Check proof PNG & HTML exist and reference all 8 WAVs
    assert (REPO_ROOT / "docs" / "music_of_earth_proof.png").stat().st_size > 20000
    html = (REPO_ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    for pin in pins:
        fname = Path(pin["wav_file"]).name
        assert fname in html, f"docs/index.html missing audio link for {fname}"

    check_hygiene()

    strict_n = check_strict_sums() if args.strict_sums else 0
    print(
        f"VERIFY_MUSIC_OF_EARTH_OK | clips=8/8 | tests=MOE-T1..T5 | "
        f"niche_med_cos={t1['off_diagonal_spectral_cosine_median']} "
        f"(<0.20: {t1['pairs_below_0_20_overlap']}/{t1['n_pairs']}) | "
        f"max_speech_ker={t2['max_speech_ker_erased_pct']}% | "
        f"cos_475_705={t3['spectral_overlaps']['deepsea_475nm_vs_malacosteus_705nm']} | "
        f"rgb_pol=0.0% | orphan_err={t4['zero_receiver_unarchived_map_error_rate']} | "
        f"groups=7 | toggle_off=0.0 | strict_sums={strict_n}"
    )


if __name__ == "__main__":
    main()
