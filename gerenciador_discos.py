#!/usr/bin/env python3
"""Lista os discos de música de um resource pack do Minecraft e converte MP3 para OGG Vorbis mono."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

# Garante acentuação correta no terminal do Windows
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_PACK_DIR = SCRIPT_DIR / "Custom_Discs"

# Nomes originais (jukebox_song.minecraft.<id>) dos 21 discos presentes nesta versão
DEFAULT_DISCS: dict[str, str] = {
    "11": "C418 - 11",
    "13": "C418 - 13",
    "5": "Samuel Åberg - 5",
    "blocks": "C418 - blocks",
    "cat": "C418 - cat",
    "chirp": "C418 - chirp",
    "creator": "Lena Raine - Creator",
    "creator_music_box": "Lena Raine - Creator (Music Box)",
    "far": "C418 - far",
    "lava_chicken": "Hyper Potions - Lava Chicken",
    "mall": "C418 - mall",
    "mellohi": "C418 - mellohi",
    "otherside": "Lena Raine - otherside",
    "pigstep": "Lena Raine - Pigstep",
    "precipice": "Aaron Cherof - Precipice",
    "relic": "Aaron Cherof - Relic",
    "stal": "C418 - stal",
    "strad": "C418 - strad",
    "tears": "Amos Roddy - Tears",
    "wait": "C418 - wait",
    "ward": "C418 - ward",
}

DEFAULT_LANGS: tuple[str, ...] = ("en_us", "pt_br")


def find_tool(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise RuntimeError(
            f"'{name}' não foi encontrado no PATH. Instale o FFmpeg para usar este recurso."
        )
    return path


def clean_path_input(raw: str) -> Path:
    return Path(raw.strip().strip('"').strip("'")).expanduser()


def format_duration(seconds: float | None) -> str:
    if seconds is None:
        return "-"
    total = int(round(seconds))
    mins, secs = divmod(total, 60)
    return f"{mins}:{secs:02d}"


def format_size(num_bytes: int | None) -> str:
    if num_bytes is None:
        return "-"
    return f"{num_bytes / (1024 * 1024):.2f} MB"


def probe_audio(file_path: Path) -> dict:
    """Lê codec, canais, taxa de amostragem, bitrate, duração e tamanho via ffprobe."""
    ffprobe = find_tool("ffprobe")
    cmd = [
        ffprobe,
        "-v",
        "error",
        "-select_streams",
        "a:0",
        "-show_entries",
        "stream=codec_name,channels,sample_rate,bit_rate:format=duration,size",
        "-of",
        "json",
        str(file_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        return {"error": result.stderr.strip() or "falha ao ler metadados"}

    data = json.loads(result.stdout)
    streams = data.get("streams") or []
    fmt = data.get("format") or {}
    stream = streams[0] if streams else {}

    def to_int(value: object) -> int | None:
        try:
            return int(value)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return None

    def to_float(value: object) -> float | None:
        try:
            return float(value)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return None

    return {
        "codec": stream.get("codec_name"),
        "channels": to_int(stream.get("channels")),
        "sample_rate": to_int(stream.get("sample_rate")),
        "bit_rate": to_int(stream.get("bit_rate")),
        "duration": to_float(fmt.get("duration")),
        "size": to_int(fmt.get("size")) or file_path.stat().st_size,
    }


def load_lang_file(pack_dir: Path, lang_code: str) -> dict[str, str]:
    lang_file = pack_dir / "assets" / "minecraft" / "lang" / f"{lang_code}.json"
    if not lang_file.exists():
        return {}
    with lang_file.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_lang_file(pack_dir: Path, lang_code: str, data: dict[str, str]) -> Path:
    lang_file = pack_dir / "assets" / "minecraft" / "lang" / f"{lang_code}.json"
    lang_file.parent.mkdir(parents=True, exist_ok=True)
    with lang_file.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return lang_file


def update_disc_lang(
    pack_dir: Path,
    disc_id: str,
    title: str,
    artist: str | None = None,
    lang_codes: tuple[str, ...] = DEFAULT_LANGS,
) -> list[Path]:
    """Atualiza nome e descrição (artista) de um disco nos arquivos de idioma informados."""
    disc_id = disc_id.removesuffix(".ogg")
    updated_files: list[Path] = []
    for code in lang_codes:
        data = load_lang_file(pack_dir, code)
        data[f"jukebox_song.minecraft.{disc_id}"] = title
        data[f"item.minecraft.music_disc_{disc_id}"] = title
        if artist is not None and artist.strip() != "":
            data[f"item.minecraft.music_disc_{disc_id}.desc"] = artist.strip()
        updated_files.append(save_lang_file(pack_dir, code, data))
    return updated_files


def sync_en_us_to_pt_br(pack_dir: Path) -> tuple[Path, list[str]]:
    """Copia para pt_br.json apenas as chaves de discos alterados no en_us.json."""
    en_us = load_lang_file(pack_dir, "en_us")
    if not en_us:
        raise FileNotFoundError(
            f"Arquivo en_us.json não encontrado em: {pack_dir / 'assets' / 'minecraft' / 'lang'}"
        )

    pt_br = load_lang_file(pack_dir, "pt_br")
    synced_discs: list[str] = []

    disc_ids: set[str] = set(DEFAULT_DISCS.keys())
    for key in en_us:
        if key.startswith("jukebox_song.minecraft."):
            disc_ids.add(key.removeprefix("jukebox_song.minecraft."))
        elif key.startswith("item.minecraft.music_disc_") and not key.endswith(".desc"):
            disc_ids.add(key.removeprefix("item.minecraft.music_disc_"))

    for disc_id in sorted(disc_ids):
        default_name = DEFAULT_DISCS.get(disc_id)
        jukebox_key = f"jukebox_song.minecraft.{disc_id}"
        item_key = f"item.minecraft.music_disc_{disc_id}"
        desc_key = f"item.minecraft.music_disc_{disc_id}.desc"

        jukebox_val = en_us.get(jukebox_key)
        item_val = en_us.get(item_key)
        desc_val = en_us.get(desc_key)

        name_changed = (jukebox_val and default_name and jukebox_val != default_name) or (
            item_val and item_val != "Music Disc"
        )
        if not name_changed:
            continue

        if jukebox_val is not None:
            pt_br[jukebox_key] = jukebox_val
        if item_val is not None:
            pt_br[item_key] = item_val
        if desc_val is not None:
            pt_br[desc_key] = desc_val
        synced_discs.append(disc_id)

    saved_path = save_lang_file(pack_dir, "pt_br", pt_br)
    return saved_path, synced_discs


def parse_langs(raw: str) -> tuple[str, ...]:
    langs = tuple(part.strip().removesuffix(".json") for part in raw.split(",") if part.strip())
    return langs or DEFAULT_LANGS


def load_disc_entries(pack_dir: Path) -> list[dict]:
    records_dir = pack_dir / "assets" / "minecraft" / "sounds" / "records"

    if not pack_dir.exists():
        raise FileNotFoundError(f"Pasta da textura não encontrada: {pack_dir}")

    lang = load_lang_file(pack_dir, "en_us")
    pt_br = load_lang_file(pack_dir, "pt_br")

    disc_ids: set[str] = set(DEFAULT_DISCS.keys())
    for source_lang in (lang, pt_br):
        for key in source_lang:
            if key.startswith("jukebox_song.minecraft."):
                disc_ids.add(key.removeprefix("jukebox_song.minecraft."))
            elif key.startswith("item.minecraft.music_disc_") and not key.endswith(".desc"):
                disc_ids.add(key.removeprefix("item.minecraft.music_disc_"))

    ogg_files: dict[str, Path] = {}
    if records_dir.exists():
        for ogg in records_dir.glob("*.ogg"):
            ogg_files[ogg.stem] = ogg
            disc_ids.add(ogg.stem)

    has_ffprobe = shutil.which("ffprobe") is not None
    entries: list[dict] = []

    for disc_id in sorted(disc_ids):
        default_name = DEFAULT_DISCS.get(disc_id)
        jukebox_name = lang.get(f"jukebox_song.minecraft.{disc_id}")
        item_name = lang.get(f"item.minecraft.music_disc_{disc_id}")
        item_desc = lang.get(f"item.minecraft.music_disc_{disc_id}.desc")

        audio_path = ogg_files.get(disc_id)
        audio_info = probe_audio(audio_path) if (audio_path and has_ffprobe) else None

        name_changed = False
        if jukebox_name and default_name and jukebox_name != default_name:
            name_changed = True
        if item_name and item_name != "Music Disc":
            name_changed = True

        pt_br_jukebox = pt_br.get(f"jukebox_song.minecraft.{disc_id}")
        pt_br_item = pt_br.get(f"item.minecraft.music_disc_{disc_id}")
        has_pt_br = bool(
            (pt_br_jukebox and (not default_name or pt_br_jukebox != default_name))
            or (pt_br_item and pt_br_item != "Music Disc")
        )
        if has_pt_br:
            name_changed = True

        has_audio = audio_path is not None
        if has_audio and name_changed:
            status = "ALTERADO"
        elif has_audio:
            status = "SÓ ÁUDIO"
        elif name_changed:
            status = "SÓ NOME"
        else:
            status = "Original"

        warnings: list[str] = []
        if has_audio and audio_info and "error" not in audio_info:
            if audio_info.get("channels") != 1:
                warnings.append(f"{audio_info.get('channels')} canais (precisa mono)")
            if audio_info.get("codec") != "vorbis":
                warnings.append(f"codec {audio_info.get('codec')} (precisa vorbis)")
        if name_changed and jukebox_name and item_name and item_name != "Music Disc":
            if jukebox_name != item_name:
                warnings.append(f"nome no item difere: '{item_name}'")

        display_name = jukebox_name or item_name or default_name or "-"
        display_artist = item_desc if name_changed and item_desc else "-"

        if has_audio and audio_info and "error" not in audio_info:
            ch = "mono" if audio_info.get("channels") == 1 else f"{audio_info.get('channels')}ch"
            sr = f"{audio_info['sample_rate'] // 1000}kHz" if audio_info.get("sample_rate") else "?"
            br = f"{audio_info['bit_rate'] // 1000}k" if audio_info.get("bit_rate") else "?"
            dur = format_duration(audio_info.get("duration"))
            audio_summary = f"{ch} {sr} {br} {dur}"
        elif has_audio:
            audio_summary = "presente"
        else:
            audio_summary = "-"

        entries.append(
            {
                "id": disc_id,
                "status": status,
                "altered": has_audio or name_changed,
                "has_audio": has_audio,
                "name": display_name,
                "artist": display_artist,
                "jukebox_name": jukebox_name,
                "item_name": item_name,
                "default_name": default_name,
                "audio_path": audio_path,
                "audio_summary": audio_summary,
                "has_pt_br": has_pt_br,
                "size": format_size(audio_info.get("size")) if (audio_info and "error" not in audio_info) else "-",
                "warnings": warnings,
            }
        )

    return entries


def render_table(headers: list[str], rows: list[list[str]]) -> str:
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))

    def fmt_row(values: list[str]) -> str:
        return "| " + " | ".join(val.ljust(widths[i]) for i, val in enumerate(values)) + " |"

    sep = "+-" + "-+-".join("-" * w for w in widths) + "-+"
    lines = [sep, fmt_row(headers), sep]
    for row in rows:
        lines.append(fmt_row(row))
    lines.append(sep)
    return "\n".join(lines)


def show_discs_table(pack_dir: Path, only_altered: bool = False) -> list[dict]:
    entries = load_disc_entries(pack_dir)
    visible = [e for e in entries if e["altered"]] if only_altered else entries

    # Ordena colocando os alterados primeiro para facilitar a leitura
    visible.sort(key=lambda e: (not e["altered"], e["id"]))

    headers = ["Disco", "Status", "Música no Jogo", "Artista / Desc.", "pt_br", "Arquivo .ogg", "Áudio", "Tamanho"]
    rows = [
        [
            e["id"],
            e["status"],
            e["name"],
            e["artist"],
            ("Sim" if e["has_pt_br"] else "Não") if e["altered"] else "-",
            f"{e['id']}.ogg" if e["has_audio"] else "-",
            e["audio_summary"],
            e["size"],
        ]
        for e in visible
    ]

    print(f"\nResource pack: {pack_dir}")
    print(render_table(headers, rows))

    total = len(entries)
    altered_count = sum(1 for e in entries if e["altered"])
    with_audio = sum(1 for e in entries if e["has_audio"])
    print(
        f"Total de discos: {total} | Alterados: {altered_count} "
        f"(com .ogg: {with_audio}) | Originais: {total - altered_count}"
    )

    warnings = [(e["id"], w) for e in entries for w in e["warnings"]]
    if warnings:
        print("\nAvisos encontrados:")
        for disc_id, warning in warnings:
            print(f"  - [{disc_id}] {warning}")

    return entries


def convert_mp3_to_ogg_mono(
    input_file: Path,
    output_file: Path,
    bitrate: str = "96k",
    sample_rate: int = 48000,
    overwrite: bool = False,
) -> dict:
    """Converte MP3 para OGG Vorbis mono compatível com discos do Minecraft."""
    ffmpeg = find_tool("ffmpeg")

    if not input_file.exists():
        raise FileNotFoundError(f"Arquivo de entrada não encontrado: {input_file}")
    if output_file.exists() and not overwrite:
        raise FileExistsError(
            f"O arquivo de destino já existe: {output_file} (use --overwrite para substituir)"
        )

    output_file.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        ffmpeg,
        "-y" if overwrite else "-n",
        "-i",
        str(input_file),
        "-vn",                # ignora capa de álbum embutida no MP3
        "-ac",
        "1",                  # força áudio mono (obrigatório para som posicional da jukebox)
        "-ar",
        str(sample_rate),     # 48000 Hz, igual aos .ogg já usados no pack
        "-c:a",
        "libvorbis",          # codec OGG Vorbis que o Minecraft exige
        "-b:a",
        bitrate,
        str(output_file),
    ]

    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise RuntimeError(f"Erro na conversão com FFmpeg:\n{result.stderr.strip()}")

    info = probe_audio(output_file)
    if "error" in info:
        raise RuntimeError(f"Arquivo gerado, mas falha ao validar: {info['error']}")
    if info.get("channels") != 1:
        raise RuntimeError(f"Falha: o arquivo gerado não está em mono ({info.get('channels')} canais).")
    if info.get("codec") != "vorbis":
        raise RuntimeError(f"Falha: o codec gerado não é vorbis ({info.get('codec')}).")

    return info


def print_conversion_result(output_file: Path, info: dict) -> None:
    sr = info.get("sample_rate")
    br = info.get("bit_rate")
    print("\nConversão concluída e validada!")
    print(f"  Arquivo : {output_file}")
    print(f"  Codec   : {info.get('codec')}")
    print(f"  Canais  : {info.get('channels')} (mono)")
    print(f"  Taxa    : {sr} Hz" if sr else "  Taxa    : -")
    print(f"  Bitrate : {br // 1000} kbps" if br else "  Bitrate : -")
    print(f"  Duração : {format_duration(info.get('duration'))}")
    print(f"  Tamanho : {format_size(info.get('size'))}")


def select_disc_id(entries: list[dict]) -> str | None:
    print("\nDiscos disponíveis:")
    for i, e in enumerate(entries, start=1):
        marker = f" [{e['status']}]" if e["altered"] else ""
        print(f"  {i:2d}) {e['id']:<18} - {e['name']}{marker}")
    sel = input("\nDigite o número ou o ID do disco (ex: cat): ").strip()
    if sel.isdigit():
        idx = int(sel)
        if 1 <= idx <= len(entries):
            return entries[idx - 1]["id"]
        return None
    cleaned = sel.removesuffix(".ogg")
    return cleaned or None


def prompt_update_lang(pack_dir: Path, disc_id: str) -> None:
    title = input("Nome da música no jogo (Enter para cancelar): ").strip()
    if not title:
        print("Edição cancelada.")
        return
    artist = input("Artista / descrição (Enter para não alterar): ").strip()
    files = update_disc_lang(
        pack_dir=pack_dir,
        disc_id=disc_id,
        title=title,
        artist=artist if artist else None,
    )
    print("\nArquivos de idioma atualizados:")
    for path in files:
        print(f"  - {path}")


def prompt_rename_disc(pack_dir: Path) -> None:
    entries = load_disc_entries(pack_dir)
    disc_id = select_disc_id(entries)
    if not disc_id:
        print("Disco inválido.")
        return
    prompt_update_lang(pack_dir, disc_id)


def prompt_convert_single(pack_dir: Path) -> None:
    raw_in = input("\nCaminho do arquivo .mp3 (pode arrastar aqui): ").strip()
    if not raw_in:
        print("Cancelado.")
        return
    input_file = clean_path_input(raw_in)
    if not input_file.exists():
        print(f"Arquivo não encontrado: {input_file}")
        return

    entries = load_disc_entries(pack_dir)
    records_dir = pack_dir / "assets" / "minecraft" / "sounds" / "records"

    print("\nOnde deseja salvar o .ogg?")
    print("  1) Direto na pasta records/ da textura (escolher um disco)")
    print("  2) Na mesma pasta do .mp3 (ou informar caminho)")
    dest_choice = input("Escolha [1/2] (padrão 2): ").strip() or "2"

    disc_id: str | None = None
    if dest_choice == "1":
        disc_id = select_disc_id(entries)
        if not disc_id:
            print("Disco inválido.")
            return
        output_file = records_dir / f"{disc_id}.ogg"
    else:
        default_out = input_file.with_suffix(".ogg")
        raw_out = input(f"Caminho de saída (Enter = {default_out}): ").strip()
        output_file = clean_path_input(raw_out) if raw_out else default_out
        if output_file.suffix.lower() != ".ogg":
            output_file = output_file.with_suffix(".ogg")

    bitrate = input("Bitrate de áudio (Enter = 96k, padrão do pack): ").strip() or "96k"

    overwrite = False
    if output_file.exists():
        ans = input(f"'{output_file.name}' já existe. Substituir? [s/N]: ").strip().lower()
        if ans not in {"s", "sim", "y", "yes"}:
            print("Conversão cancelada.")
            return
        overwrite = True

    try:
        info = convert_mp3_to_ogg_mono(
            input_file=input_file,
            output_file=output_file,
            bitrate=bitrate,
            overwrite=overwrite,
        )
        print_conversion_result(output_file, info)
    except Exception as exc:
        print(f"Erro: {exc}")
        return

    if disc_id:
        ans = input(
            f"\nAtualizar nome e descrição de '{disc_id}' em en_us.json e pt_br.json? [S/n]: "
        ).strip().lower()
        if ans in {"", "s", "sim", "y", "yes"}:
            prompt_update_lang(pack_dir, disc_id)


def prompt_convert_folder() -> None:
    raw_dir = input("\nPasta com arquivos .mp3 (pode arrastar aqui): ").strip()
    if not raw_dir:
        print("Cancelado.")
        return
    folder = clean_path_input(raw_dir)
    if not folder.is_dir():
        print(f"Pasta não encontrada: {folder}")
        return

    mp3_files = sorted(folder.glob("*.mp3"))
    if not mp3_files:
        print("Nenhum arquivo .mp3 encontrado nessa pasta.")
        return

    raw_out = input("Pasta de saída (Enter = subpasta 'ogg_mono'): ").strip()
    out_dir = clean_path_input(raw_out) if raw_out else (folder / "ogg_mono")
    bitrate = input("Bitrate de áudio (Enter = 96k, padrão do pack): ").strip() or "96k"
    overwrite = input("Substituir arquivos .ogg já existentes? [s/N]: ").strip().lower() in {
        "s",
        "sim",
        "y",
        "yes",
    }

    ok = 0
    for mp3 in mp3_files:
        dest = out_dir / mp3.with_suffix(".ogg").name
        try:
            info = convert_mp3_to_ogg_mono(
                input_file=mp3,
                output_file=dest,
                bitrate=bitrate,
                overwrite=overwrite,
            )
            dur = format_duration(info.get("duration"))
            print(f"  [OK] {mp3.name} -> {dest.name} (mono, {info.get('sample_rate')} Hz, {dur})")
            ok += 1
        except Exception as exc:
            print(f"  [ERRO] {mp3.name}: {exc}")

    print(f"\nConcluído: {ok}/{len(mp3_files)} convertidos em '{out_dir}'.")


def interactive_menu(pack_dir: Path) -> None:
    while True:
        print("\n=== Gerenciador de Discos do Minecraft ===")
        print("  1) Listar tabela de todos os discos")
        print("  2) Listar apenas discos alterados")
        print("  3) Converter um .mp3 para .ogg mono")
        print("  4) Converter uma pasta de .mp3 para .ogg mono")
        print("  5) Editar nome e descrição de um disco (en_us + pt_br)")
        print("  6) Sincronizar nomes alterados de en_us.json para pt_br.json")
        print("  0) Sair")
        choice = input("\nEscolha uma opção: ").strip()

        try:
            if choice == "1":
                show_discs_table(pack_dir, only_altered=False)
            elif choice == "2":
                show_discs_table(pack_dir, only_altered=True)
            elif choice == "3":
                prompt_convert_single(pack_dir)
            elif choice == "4":
                prompt_convert_folder()
            elif choice == "5":
                prompt_rename_disc(pack_dir)
            elif choice == "6":
                saved, synced = sync_en_us_to_pt_br(pack_dir)
                print(
                    f"\nSincronizado {len(synced)} disco(s) em '{saved}': "
                    f"{', '.join(synced) if synced else 'nenhum'}"
                )
            elif choice == "0":
                break
            else:
                print("Opção inválida.")
        except Exception as exc:
            print(f"Erro: {exc}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Lista discos de um resource pack do Minecraft e converte MP3 para OGG Vorbis mono."
    )
    parser.add_argument(
        "--pack",
        type=Path,
        default=DEFAULT_PACK_DIR,
        help=f"Caminho da pasta do resource pack (padrão: {DEFAULT_PACK_DIR})",
    )

    sub = parser.add_subparsers(dest="command")

    p_list = sub.add_parser("list", help="Mostra a tabela de discos do resource pack")
    p_list.add_argument(
        "--altered-only",
        action="store_true",
        help="Mostra apenas os discos que foram alterados",
    )

    p_conv = sub.add_parser("convert", help="Converte um arquivo .mp3 para .ogg Vorbis mono")
    p_conv.add_argument("input", type=Path, help="Caminho do arquivo .mp3 de entrada")
    dest_group = p_conv.add_mutually_exclusive_group()
    dest_group.add_argument("-o", "--output", type=Path, help="Caminho do .ogg de saída")
    dest_group.add_argument(
        "--disc",
        type=str,
        help="ID do disco (ex: cat, wait, ward) para salvar direto em assets/minecraft/sounds/records/",
    )
    p_conv.add_argument("--bitrate", default="96k", help="Bitrate Vorbis (padrão: 96k)")
    p_conv.add_argument(
        "--sample-rate", type=int, default=48000, help="Taxa de amostragem em Hz (padrão: 48000)"
    )
    p_conv.add_argument(
        "--overwrite", action="store_true", help="Substitui o arquivo de saída se já existir"
    )
    p_conv.add_argument(
        "--title",
        type=str,
        default=None,
        help="Atualiza o nome da música no jogo (use com --disc)",
    )
    p_conv.add_argument(
        "--artist",
        type=str,
        default=None,
        help="Atualiza o artista/descrição do disco (use com --disc e --title)",
    )
    p_conv.add_argument(
        "--lang",
        type=str,
        default=",".join(DEFAULT_LANGS),
        help="Idiomas a atualizar separados por vírgula (padrão: en_us,pt_br)",
    )

    p_rename = sub.add_parser(
        "rename", help="Altera nome e descrição de um disco em en_us.json e pt_br.json"
    )
    p_rename.add_argument("disc", type=str, help="ID do disco (ex: cat, wait, ward)")
    p_rename.add_argument("--title", required=True, type=str, help="Nome da música no jogo")
    p_rename.add_argument("--artist", type=str, default=None, help="Artista / descrição")
    p_rename.add_argument(
        "--lang",
        type=str,
        default=",".join(DEFAULT_LANGS),
        help="Idiomas a atualizar separados por vírgula (padrão: en_us,pt_br)",
    )

    sub.add_parser(
        "sync-lang",
        help="Copia os nomes alterados dos discos de en_us.json para pt_br.json",
    )

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    pack_dir = args.pack.expanduser().resolve()

    if args.command is None:
        interactive_menu(pack_dir)
        return 0

    try:
        if args.command == "list":
            show_discs_table(pack_dir, only_altered=args.altered_only)
            return 0

        if args.command == "convert":
            if args.disc:
                disc_id = args.disc.removesuffix(".ogg")
                output_file = pack_dir / "assets" / "minecraft" / "sounds" / "records" / f"{disc_id}.ogg"
            elif args.output:
                output_file = args.output.expanduser().resolve()
            else:
                output_file = args.input.expanduser().resolve().with_suffix(".ogg")

            info = convert_mp3_to_ogg_mono(
                input_file=args.input.expanduser().resolve(),
                output_file=output_file,
                bitrate=args.bitrate,
                sample_rate=args.sample_rate,
                overwrite=args.overwrite,
            )
            print_conversion_result(output_file, info)

            if args.title:
                if not args.disc:
                    raise ValueError("Use --disc <id> junto com --title para atualizar o idioma.")
                files = update_disc_lang(
                    pack_dir=pack_dir,
                    disc_id=args.disc,
                    title=args.title,
                    artist=args.artist,
                    lang_codes=parse_langs(args.lang),
                )
                print("\nArquivos de idioma atualizados:")
                for path in files:
                    print(f"  - {path}")
            return 0

        if args.command == "rename":
            files = update_disc_lang(
                pack_dir=pack_dir,
                disc_id=args.disc,
                title=args.title,
                artist=args.artist,
                lang_codes=parse_langs(args.lang),
            )
            print("Arquivos de idioma atualizados:")
            for path in files:
                print(f"  - {path}")
            return 0

        if args.command == "sync-lang":
            saved, synced = sync_en_us_to_pt_br(pack_dir)
            print(
                f"Sincronizado {len(synced)} disco(s) em '{saved}': "
                f"{', '.join(synced) if synced else 'nenhum'}"
            )
            return 0
    except Exception as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
