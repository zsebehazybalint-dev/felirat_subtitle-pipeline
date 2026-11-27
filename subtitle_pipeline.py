#!/usr/bin/env python
"""Helyi magyar -> angol SRT es beszelocimkes leirat pipeline (belepesi pont).

A script barhonnan futtathato: a sajat mappajabol oldja fel a 'src' csomagot es
az alapertelmezett config.json-t, igy nem kell a projektmappaban allni.

Peldak (a leiratoz.cmd wrapperrel barhonnan is mukodik):
    python subtitle_pipeline.py 13epizod.mp4 --mode all
    python subtitle_pipeline.py a.mp4 b.mp4 c.mp4 --mode all        # tobb fajl sorban
    python subtitle_pipeline.py --input-dir "D:\\felvetelek" --mode all
    python subtitle_pipeline.py --mode all                           # a 0_hang mappa feldolgozasa
    python subtitle_pipeline.py "D:\\x.mp4" --output-dir "D:\\kesz"    # egyeni kimeneti mappa
    python subtitle_pipeline.py 13epizod.mp4 --mode all --lang hu     # csak magyar
    python subtitle_pipeline.py 13epizod.mp4 --from-json output/13epizod/13epizod_whisperx_raw.json
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

# --- A script sajat mappaja legyen a projekt gyokere (barhonnan futtathato) ---
_PROJECT_ROOT = Path(__file__).resolve().parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))


def _venv_python() -> Path:
    """A projekt virtualis kornyezetenek Python-ja."""
    if os.name == "nt":
        return _PROJECT_ROOT / ".venv" / "Scripts" / "python.exe"
    return _PROJECT_ROOT / ".venv" / "bin" / "python"


def ensure_venv() -> None:
    """Ha nem a projekt venv Python-javal futunk, automatikusan atvaltunk ra.

    Igy a 'python subtitle_pipeline.py ...' venv-aktivalas nelkul is mukodik.
    Csak a __main__ agbol hivjuk (importalaskor NEM fut, hogy a teszteket es a
    programozott importot ne zavarja). Vegtelen ujrainditast a _SUBPIPE_REEXEC
    kornyezeti valtozo akadalyoz meg.
    """
    if os.environ.get("_SUBPIPE_REEXEC") == "1":
        return
    venv_py = _venv_python()
    if not venv_py.exists():
        return  # nincs venv - fusson a jelenlegi interpreterrel (ertheto hibat ad)
    try:
        if Path(sys.executable).resolve() == venv_py.resolve():
            return  # mar a venv-ben futunk
    except Exception:  # noqa: BLE001
        pass
    env = dict(os.environ)
    env["_SUBPIPE_REEXEC"] = "1"
    print(f"[venv] Atvaltas a projekt virtualis kornyezetere: {venv_py}",
          file=sys.stderr)
    proc = subprocess.run(
        [str(venv_py), os.path.abspath(__file__), *sys.argv[1:]], env=env
    )
    sys.exit(proc.returncode)


from src.config import Config  # noqa: E402
from src.logging_setup import setup_logging  # noqa: E402
from src.checks import run_preflight, PreflightError  # noqa: E402
from src.llm import LLMError  # noqa: E402
from src.pipeline import run_pipeline  # noqa: E402


# Tamogatott media-kiterjesztesek a mappa-alapu (--input-dir / 0_hang) beolvasashoz.
MEDIA_EXTS = {
    ".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v",
    ".wav", ".mp3", ".m4a", ".flac", ".aac", ".ogg", ".opus",
}

# Az alapertelmezett gyujtomappa, ha se fajlt, se --input-dir-t nem adnak meg.
DEFAULT_DROP_DIR = _PROJECT_ROOT / "0_hang"


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="subtitle_pipeline.py",
        description=(
            "Helyi, WhisperX + Ollama alapu magyar -> angol felirat- es "
            "leirat-pipeline beszelocimkezessel. Egy vagy tobb fajl, vagy egy "
            "egesz mappa (pl. 0_hang) sorban feldolgozhato."
        ),
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "inputs",
        nargs="*",
        help="Egy vagy tobb bemeneti video-/hangfajl (pl. 13epizod.mp4 masik.mp4). "
             "Ha nincs megadva es --input-dir sincs, a 0_hang mappa tartalma fut.",
    )
    parser.add_argument(
        "--input-dir",
        default=None,
        help="Egy mappa, amelynek OSSZES media-fajljat sorban feldolgozza.",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Kimeneti gyoker feluliras. Ide keszul minden felvetel sajat "
             "almappaja. Ha nincs megadva, a config.json 'output_dir' erteke "
             "(alap: a projekt 'output' mappaja). Abszolut utvonal ajanlott.",
    )
    parser.add_argument(
        "--mode",
        choices=["subtitle", "transcript", "all"],
        default="all",
        help="Kimeneti mod: subtitle (SRT), transcript (HTML), all (mindketto).",
    )
    parser.add_argument(
        "--lang",
        choices=["both", "hu", "en"],
        default="both",
        help="Melyik nyelvhez keszuljon kesz fajl: both (magyar+angol), "
             "hu (csak magyar; a forditas nem fut), en (csak angol).",
    )
    parser.add_argument(
        "--config",
        default=None,
        help="Opcionalis config.json utvonala. Ha nincs, a projekt config.json-ja, "
             "annak hianyaban alapertelmezett ertekek.",
    )
    parser.add_argument(
        "--glossary",
        default=None,
        help="Opcionalis szoszedet (.txt), soronkent 'magyar = angol'. "
             "Csak a forditasi promptba kerul.",
    )
    parser.add_argument(
        "--from-json",
        default=None,
        help="Meglevo WhisperX nyers JSON utvonala; ilyenkor a WhisperX nem "
             "fut ujra, de az LLM lepesek igen. Csak EGYETLEN bemenettel.",
    )
    parser.add_argument(
        "--export-only",
        action="store_true",
        help="Csak ujraexportalas a meglevo *_hu_llm_cleaned.json es "
             "*_en_llm_translated.json alapjan; sem WhisperX, sem LLM nem fut.",
    )
    parser.add_argument(
        "--reuse-cleaned",
        action="store_true",
        help="Folytatas a meglevo *_hu_llm_cleaned.json-bol: a WhisperX es a "
             "magyar javitas nem fut ujra, csak a forditas + export.",
    )
    parser.add_argument(
        "--no-clean",
        action="store_true",
        help="A magyar javito LLM-lepes kihagyasa: eleg a nyers WhisperX-leirat "
             "(a nyers szoveg lesz a vegleges). --lang hu-val kombinalva "
             "egyaltalan nem fut LLM.",
    )
    parser.add_argument(
        "--skip-existing",
        action="store_true",
        help="Azokat a fajlokat, amelyeknek mar van kesz kimenete a kimeneti "
             "mappaban (SRT vagy HTML), kihagyja. Igy a 0_hang mappa ujra "
             "futtathato anelkul, hogy a mar kesz fajlokat ujrafeldolgozna.",
    )
    parser.add_argument(
        "--keep-existing-srt",
        action="store_true",
        help="Ha egy felvetelnek mar van SRT-je a kimeneti mappajaban, azt nem "
             "irja felul / keszit ujat - de a tobbi kimenetet (pl. HTML "
             "--mode all/transcript eseten) elkesziti. A WhisperX+LLM lepesek "
             "ettol fuggetlenul lefutnak, mert a HTML-hez is kell a leirat.",
    )
    return parser.parse_args(argv)


def _resolve_config_path(arg_config) -> str | None:
    """A megadott config, vagy a projekt config.json-ja, ha letezik."""
    if arg_config:
        return arg_config
    default = _PROJECT_ROOT / "config.json"
    return str(default) if default.exists() else None


def _apply_dir_overrides(cfg: Config, output_dir_arg) -> None:
    """Kimeneti/naplo mappak feloldasa. A relativ config-ertekek a projekt
    gyokerehez kepest, a --output-dir viszont a jelenlegi mappahoz kepest
    (vagy abszolutkent) ertelmezodik."""
    if output_dir_arg:
        cfg.output_dir = str(Path(output_dir_arg).expanduser().resolve())
    else:
        p = Path(cfg.output_dir)
        if not p.is_absolute():
            p = _PROJECT_ROOT / p
        cfg.output_dir = str(p)

    lp = Path(cfg.logs_dir)
    if not lp.is_absolute():
        lp = _PROJECT_ROOT / lp
    cfg.logs_dir = str(lp)


def _collect_media(folder: Path) -> list[Path]:
    """Egy mappa media-fajljai, nev szerint rendezve (nem rekurzivan)."""
    if not folder.exists():
        return []
    files = [
        p for p in sorted(folder.iterdir())
        if p.is_file() and p.suffix.lower() in MEDIA_EXTS
    ]
    return files


def _output_done(output_root: Path, stem: str) -> bool:
    """Igaz, ha a felvetelnek mar van kesz kimenete (SRT vagy HTML) a mappajaban."""
    d = output_root / stem
    if not d.is_dir():
        return False
    for pattern in ("*.srt", "*_transcript.html"):
        if any(d.glob(pattern)):
            return True
    return False


def _sibling_done(input_file: Path) -> bool:
    """Igaz, ha a bemeneti fajl MELLETT (ugyanabban a mappaban, ugyanazzal a
    nevvel) mar van kesz .srt vagy *_transcript.html - pl. a 0_hang mappaba
    manualisan visszatett kesz feliratok eseten."""
    folder = input_file.parent
    stem = input_file.stem
    if (folder / f"{stem}.srt").exists():
        return True
    return any(folder.glob(f"{stem}*_transcript.html"))


def _resolve_inputs(args) -> list[Path]:
    """Eldonti, mely fajlokat kell feldolgozni (fajlok / mappa / 0_hang).

    Ha egy megadott bemenet MAPPA, akkor annak a media-fajljait vesszuk (mintha
    --input-dir lenne) - igy fajlt es mappat is meg lehet adni bemenetkent.
    """
    if args.inputs:
        result: list[Path] = []
        for x in args.inputs:
            p = Path(x)
            if p.is_dir():
                result.extend(_collect_media(p))
            else:
                result.append(p)
        return result
    if args.input_dir:
        return _collect_media(Path(args.input_dir))
    return _collect_media(DEFAULT_DROP_DIR)


def _process_one(input_file: Path, cfg: Config, args) -> list:
    """Egyetlen fajl feldolgozasa. Kivetelt dobhat (a hivo kezeli)."""
    base_name = input_file.stem  # KOTELEZO fajlnevszabaly: kiterjesztes nelkuli nev
    logger = setup_logging(Path(cfg.logs_dir), base_name)

    logger.info("=== Pipeline inditasa ===")
    logger.info("Bemenet: %s | mod: %s | lang: %s | base_name: %s",
                input_file, args.mode, args.lang, base_name)
    logger.info("Kimeneti mappa: %s", Path(cfg.output_dir) / base_name)
    logger.debug("Effektiv config: %s", cfg.as_dict())

    need_whisperx = not (args.export_only or args.from_json or args.reuse_cleaned)
    need_clean_llm = not (args.export_only or args.reuse_cleaned or args.no_clean)
    need_translate_llm = (not args.export_only) and (args.lang in ("both", "en"))

    run_preflight(
        input_file=input_file,
        cfg=cfg,
        need_whisperx=need_whisperx,
        need_clean_llm=need_clean_llm,
        need_translate_llm=need_translate_llm,
    )
    written = run_pipeline(
        input_file=input_file,
        base_name=base_name,
        cfg=cfg,
        mode=args.mode,
        from_json=args.from_json,
        export_only=args.export_only,
        reuse_cleaned=args.reuse_cleaned,
        lang=args.lang,
        no_clean=args.no_clean,
        glossary_path=args.glossary,
        keep_existing_srt=args.keep_existing_srt,
    )
    logger.info("=== Sikeres futas: %s ===", base_name)
    for p in written:
        logger.info("  -> %s", p)
    return written


def main(argv=None) -> int:
    args = parse_args(argv)

    cfg = Config.load(_resolve_config_path(args.config))
    _apply_dir_overrides(cfg, args.output_dir)

    inputs = _resolve_inputs(args)
    if not inputs:
        print(
            "Nincs feldolgozando fajl. Tegyel media-fajlokat a '0_hang' mappaba, "
            "vagy adj meg fajlokat / --input-dir erteket.\n"
            f"0_hang helye: {DEFAULT_DROP_DIR}",
            file=sys.stderr,
        )
        return 2

    # Mar kesz fajlok kihagyasa (ujra futtathato a 0_hang mappa).
    if args.skip_existing:
        output_root = Path(cfg.output_dir)
        kept, skipped = [], []
        for p in inputs:
            done = _output_done(output_root, p.stem) or _sibling_done(p)
            (skipped if done else kept).append(p)
        if skipped:
            print(f"Kihagyva (mar van kesz kimenet), {len(skipped)} db:")
            for p in skipped:
                print(f"  - {p.name}")
        inputs = kept
        if not inputs:
            print("\nMinden fajlnak van mar kesz kimenete - nincs mit feldolgozni.")
            return 0

    if args.from_json and len(inputs) != 1:
        print(
            "A --from-json csak EGYETLEN bemeneti fajllal hasznalhato "
            f"(most {len(inputs)} van).",
            file=sys.stderr,
        )
        return 2

    print(f"Feldolgozando fajlok ({len(inputs)}):")
    for p in inputs:
        print(f"  - {p}")
    print(f"Kimeneti gyoker: {cfg.output_dir}\n")

    ok, failed = [], []
    for idx, input_file in enumerate(inputs, start=1):
        print(f"\n===== [{idx}/{len(inputs)}] {input_file.name} =====")
        try:
            _process_one(input_file, cfg, args)
            ok.append(input_file)
        except PreflightError as e:
            print(f"[HIBA] Elofeltetel-hiba ({input_file.name}): {e}", file=sys.stderr)
            failed.append((input_file, f"elofeltetel: {e}"))
        except LLMError as e:
            print(f"[HIBA] LLM-hiba ({input_file.name}): {e}", file=sys.stderr)
            failed.append((input_file, f"LLM: {e}"))
        except FileNotFoundError as e:
            print(f"[HIBA] Hianyzo fajl ({input_file.name}): {e}", file=sys.stderr)
            failed.append((input_file, f"hianyzo fajl: {e}"))
        except Exception as e:  # noqa: BLE001 - egy fajl hibaja ne allitsa le a tobbit
            print(f"[HIBA] Varatlan hiba ({input_file.name}): {e}", file=sys.stderr)
            failed.append((input_file, f"varatlan: {e}"))

    # --- Osszegzes ---
    print("\n===== Osszegzes =====")
    print(f"Sikeres: {len(ok)} / {len(inputs)}")
    for p in ok:
        print(f"  OK    {p.name} -> {Path(cfg.output_dir) / p.stem}")
    if failed:
        print(f"Sikertelen: {len(failed)}")
        for p, why in failed:
            print(f"  HIBA  {p.name}: {why}")

    return 0 if not failed else 1


if __name__ == "__main__":
    ensure_venv()  # ha kell, atvalt a venv Python-jara (system python-bol inditva)
    sys.exit(main())
