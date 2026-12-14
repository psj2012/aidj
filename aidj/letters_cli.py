"""听众来信相关的命令行动作（独立成文件，避免 cli.py 越堆越长）。"""
from __future__ import annotations

import sys

from .letters import Letter, LetterBox, generate_letters


def run_letters(args, cfg, scan_tracks) -> None:
    box = LetterBox(cfg.letters.path)

    if getattr(args, "gen", 0):
        tracks = scan_tracks(cfg, args)
        try:
            new = generate_letters(cfg, tracks, args.gen, with_requests=not args.no_song)
        except Exception as exc:
            sys.exit(f"生成失败：{type(exc).__name__}: {exc}")
        for letter in new:
            box.add(letter)
        print()
        print(f"生成 {len(new)} 封 -> {box.path}")
        for letter in new:
            song = f"  [点歌《{letter.song}》]" if letter.song else ""
            print(f"  {letter.sender}（{letter.city or '—'}）：{letter.text}{song}")
        return

    if getattr(args, "add", False):
        if not args.text:
            sys.exit("--add 需要配合 --text")
        box.add(Letter(sender=args.sender or "一个听众", city=args.city or "",
                       text=args.text, song=args.song or ""))
        print(f"已写入 {box.path}")

    if getattr(args, "clear", False):
        box.save([l for l in box.load() if not l.used])
        print("已清掉播过的来信")

    if getattr(args, "reset", False):
        box.save([])
        print("信箱已清空")

    letters = box.load()
    if not letters:
        print(f"信箱是空的（{box.path}）。")
        print('用 --gen 3 自动写几封，或 --add --text "想说的话" --song "晴天" 手写一封。')
        return
    pend = sum(1 for l in letters if not l.used)
    print(f"共 {len(letters)} 封，待播 {pend} 封  ({box.path})")
    for letter in letters:
        flag = "已播" if letter.used else "待播"
        song = f"  [点歌《{letter.song}》]" if letter.song else ""
        print(f"  [{flag}] {letter.sender}（{letter.city or '—'}）：{letter.text}{song}")
