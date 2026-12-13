"""Generate the existing GitHub profile SVGs from profile-content.json.

Run: python scripts/generate_profile.py --preview-dir output/profile-preview
Check reproducibility: python scripts/generate_profile.py --check
Uses the already available Pillow only to measure the existing fonts. No runtime
scripts, external fonts, web services, commits or pushes are involved.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
from pathlib import Path
import xml.etree.ElementTree as ET

from PIL import ImageFont

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(__file__).with_name("profile-content.json")
NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", NS)
COLORS = {"canvas": "#010409", "heading": "#f0f6fc", "text": "#c9d1d9",
          "line": "#30363d", "tile": "#21262d"}
SANS = "Segoe UI, Helvetica, Arial, sans-serif"
MONO = "Consolas, ui-monospace, SFMono-Regular, monospace"


def element(parent, name, **attrs):
    return ET.SubElement(parent, f"{{{NS}}}{name}",
                         {key.replace("_", "-"): str(value) for key, value in attrs.items()})


def font_path(name):
    windows = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    candidates = {
        "regular": [windows / "segoeui.ttf", Path("/usr/share/fonts/truetype/msttcorefonts/Segoe_UI.ttf")],
        "bold": [windows / "segoeuib.ttf", Path("/usr/share/fonts/truetype/msttcorefonts/Segoe_UI_Bold.ttf")],
        "mono": [windows / "consola.ttf", Path("/usr/share/fonts/truetype/msttcorefonts/Consolas.ttf")],
    }[name]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    raise SystemExit(f"Existing profile font not found: {name}. Set WINDIR or provide the original font locally.")


class Profile:
    def __init__(self, content, language, mobile=False):
        self.content, self.language, self.mobile = content, language, mobile
        self.width = 360 if mobile else 1200
        self.padding = 20 if mobile else 64
        self.right = self.width - self.padding
        self.body_size = 20 if mobile else 17.5
        self.leading = 31 if mobile else 33
        self.y = 42 if mobile else 62
        self.root = ET.Element(f"{{{NS}}}svg", {
            "role": "img", "aria-labelledby": "title", "lang": language,
            "width": str(self.width),
        })
        element(self.root, "title", id="title").text = content["title"] + " · " + content["stack_title"]
        element(self.root, "metadata").text = "source-content-sha256:" + hashlib.sha256(SOURCE.read_bytes()).hexdigest()
        self.background = element(self.root, "rect", width=self.width, fill=COLORS["canvas"])
        self.fonts = {}
        self.groups = []
        self.bounds = []

    def measure(self, text, size, weight="regular"):
        key = (weight, size)
        if key not in self.fonts:
            self.fonts[key] = ImageFont.truetype(font_path(weight), round(size * 4))
        return self.fonts[key].getlength(text) / 4

    def group(self, **attrs):
        group = element(self.root, "g", **attrs)
        # A visible default also works in SVG renderers without SMIL support.
        delay = 0.2 + min(len(self.groups), 16) * 0.085
        duration = delay + .24
        element(group, "animate", attributeName="opacity", values="0;0;1", begin="0s",
                dur=f"{duration:.3f}s", calcMode="spline", keyTimes=f"0;{delay / duration:.6f};1",
                keySplines="0 0 1 1;0.22 1 0.36 1", fill="freeze")
        self.groups.append(group)
        return group

    def text(self, parent, text, x, y, size, weight="regular", mono=False):
        width = self.measure(text, size, "mono" if mono else weight)
        # Leave a small shaping/fallback margin; never squeeze the text to fit.
        assert x >= self.padding - .01 and x + width <= self.right - 1, (text, x, width, self.right)
        node = element(parent, "text", x=f"{x:.2f}", y=f"{y:.2f}", font_size=size,
                       font_weight="700" if weight == "bold" else "500" if mono else "400",
                       font_family=MONO if mono else SANS,
                       fill=COLORS["heading"] if weight == "bold" or mono else COLORS["text"])
        node.text = text
        node.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        self.bounds.append((x, y - size, x + width, y + size * .27))
        return width

    def wrap(self, runs, x, size):
        lines, line, cursor = [], [], x
        for value, weight in runs:
            for word in value.split():
                prefix = " " if line else ""
                width = self.measure(prefix + word, size, weight)
                if cursor + width > self.right - 3 and line:
                    lines.append(line); line, cursor = [], x
                    prefix = ""; width = self.measure(word, size, weight)
                assert cursor + width <= self.right - 1, "A word exceeds the available line width: " + word
                if line and line[-1][1] == weight:
                    line[-1] = (line[-1][0] + prefix + word, weight)
                else:
                    line.append((prefix + word, weight))
                cursor += width
        if line:
            lines.append(line)
        return lines

    def heading(self, text, size):
        group = self.group(data_role="heading")
        lines = self.wrap([(text, "bold")], self.padding, size)
        for line in lines:
            self.text(group, line[0][0], self.padding, self.y, size, "bold")
            self.y += size * 1.25
        self.y -= size * 1.25
        element(group, "line", x1=self.padding, y1=f"{self.y + 21:.2f}",
                x2=self.right, y2=f"{self.y + 21:.2f}", stroke=COLORS["line"], stroke_width=1)
        self.y += 67 if not self.mobile else 62

    def paragraph(self, runs, bullet=False, role="paragraph"):
        group = self.group(data_role=role)
        x = self.padding + (18 if bullet else 0)
        if bullet:
            # A semantic list marker, not a decorative emoji or a tile separator.
            self.text(group, "•", self.padding, self.y, self.body_size)
        start = self.y
        for line in self.wrap(runs, x, self.body_size):
            cursor = x
            for text, weight in line:
                cursor += self.text(group, text, cursor, self.y, self.body_size, weight)
            self.y += self.leading
        assert self.y > start
        self.y += 17 if self.mobile else 12

    def intro(self):
        self.heading(self.content["title"], 30 if self.mobile else 38)
        for paragraph in self.content["introduction"]:
            self.paragraph([(paragraph, "regular")])
        self.y += 12
        self.heading(self.content["areas_title"], 25 if self.mobile else 28)
        for label, body in self.content["areas"]:
            self.paragraph([(label, "bold"), (body, "regular")], bullet=True, role="focus-area")
        self.y += 12
        self.heading(self.content["focus_title"], 25 if self.mobile else 28)
        self.paragraph([(self.content["focus"], "regular")])
        self.y += 10
        return self.y

    def stack(self):
        self.heading(self.content["stack_title"], 28)
        for category, technologies in self.content["stack"]:
            group = self.group(data_role="stack-category")
            for line in self.wrap([(category, "bold")], self.padding, 22):
                self.text(group, line[0][0], self.padding, self.y, 22, "bold")
                self.y += 29
            tile_y = self.y + 4
            x = self.padding
            size, height, gap = (18, 35, 12) if self.mobile else (17, 31, 14)
            for technology in technologies:
                tile_width = self.measure(technology, size, "mono") + 16
                if x + tile_width > self.right - 3:
                    x = self.padding; tile_y += height + 12
                assert x + tile_width <= self.right - 1
                tile = element(group, "g", **{"class": "code-pill", "data-technology": technology})
                element(tile, "rect", x=f"{x:.2f}", y=f"{tile_y:.2f}", width=f"{tile_width:.2f}",
                        height=height, rx=7, fill=COLORS["tile"])
                self.text(tile, technology, x + 8, tile_y + (25 if self.mobile else 23), size, mono=True)
                x += tile_width + gap
            self.y = tile_y + height + (41 if self.mobile else 48)
        self.y -= 20
        return self.y

    def svg(self, top=0, bottom=None, title=None):
        copy = ET.fromstring(ET.tostring(self.root))
        bottom = self.y if bottom is None else bottom
        height = round(bottom - top)
        copy.set("viewBox", f"0 {top:.2f} {self.width} {height}")
        copy.set("height", str(height))
        copy.find(f"{{{NS}}}rect").set("height", str(round(self.y)))
        if title:
            copy.find(f"{{{NS}}}title").text = title
        # Each slice contains only its actual sections, with no hidden old text.
        for group in list(copy.findall(f"{{{NS}}}g")):
            positions = [float(t.get("y")) for t in group.findall(f".//{{{NS}}}text")]
            if positions and (max(positions) < top or min(positions) >= bottom):
                copy.remove(group)
        ET.indent(copy, space="  ")
        return ET.tostring(copy, encoding="unicode") + "\n"


def picture(language, part, asset_prefix="assets/"):
    alt = {
        ("de", "intro"): "Über mich, aktuelle Schwerpunkte und aktueller Fokus",
        ("de", "rest"): "Tech Stack",
        ("en", "intro"): "About me, current areas of focus and current focus",
        ("en", "rest"): "Tech Stack",
    }[language, part]
    return (f'<picture>\n'
            f'  <source media="(max-width: 640px)" srcset="{asset_prefix}profile-{language}-{part}-mobile.svg">\n'
            f'  <img src="{asset_prefix}profile-{language}-{part}.svg" alt="{alt}" width="900" loading="eager">\n'
            f'</picture>')


def readme():
    sections = []
    for language, anchor, back in [("de", "deutsch", "Nach oben"), ("en", "english", "Back to top")]:
        sections.append(f'<a id="{anchor}"></a>\n\n<div align="center">\n\n'
                        + picture(language, "intro") + "\n" + picture(language, "rest")
                        + f'\n\n[![{back}](https://img.shields.io/badge/{back.replace(" ", "_")}-24292f?style=for-the-badge)](#user-content-top)\n\n</div>')
    return ("<!-- Profile content: scripts/profile-content.json. Regenerate with python scripts/generate_profile.py. -->\n"
            '<a id="top"></a>\n\n<div align="center">\n\n'
            '[![Deutsch](https://img.shields.io/badge/Deutsch-24292f?style=for-the-badge)](#user-content-deutsch)\n'
            '[![English](https://img.shields.io/badge/English-24292f?style=for-the-badge)](#user-content-english)\n\n'
            '</div>\n\n---\n\n' + "\n\n---\n\n".join(sections) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check generated files without writing")
    parser.add_argument("--preview-dir", type=Path, help="Write local desktop/mobile previews")
    args = parser.parse_args()
    data = json.loads(SOURCE.read_text(encoding="utf-8"))
    generated = {"README.md": readme()}
    preview_svgs = {}
    for language, content in data.items():
        for mobile in [False, True]:
            profile = Profile(content, language, mobile)
            intro_end = profile.intro()
            stack_top = profile.y - (20 if mobile else 26)
            profile.y += 20
            profile.stack()
            suffix = "-mobile" if mobile else ""
            generated[f"assets/profile-{language}-intro{suffix}.svg"] = profile.svg(0, stack_top)
            generated[f"assets/profile-{language}-rest{suffix}.svg"] = profile.svg(stack_top, title=content["stack_title"])
            if not mobile:
                generated[f"assets/profile-{language}.svg"] = profile.svg()
            preview_svgs[f"profile-{language}{suffix}.svg"] = profile.svg()
    for filename, text in generated.items():
        path = ROOT / filename
        if args.check:
            if not path.is_file() or path.read_text(encoding="utf-8") != text:
                raise SystemExit("Generated file is out of date: " + filename)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="\n")
    if args.preview_dir:
        directory = args.preview_dir.resolve()
        directory.mkdir(parents=True, exist_ok=True)
        for filename, text in preview_svgs.items():
            (directory / filename).write_text(text, encoding="utf-8", newline="\n")
        prefix = Path(os.path.relpath(ROOT / "assets", directory)).as_posix() + "/"
        body = '<nav id="user-content-top"><a href="#user-content-deutsch">Deutsch</a><a href="#user-content-english">English</a></nav>'
        for language, anchor, back in [("de", "deutsch", "Nach oben"), ("en", "english", "Back to top")]:
            body += f'<section id="user-content-{anchor}" lang="{language}">'
            body += picture(language, "intro", html.escape(prefix)) + picture(language, "rest", html.escape(prefix))
            body += f'<p><a href="#user-content-top">{back}</a></p></section>'
        preview = ('<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                   '<title>Profilvorschau · Deutsch / English</title><style>'
                   'html{background:#010409;color:#c9d1d9;scroll-behavior:auto}body{margin:0 auto;max-width:900px;padding:20px 12px;font-family:Segoe UI,Helvetica,Arial,sans-serif}'
                   'nav{display:flex;justify-content:center;gap:12px;padding:12px}a{color:#f0f6fc}a:focus-visible{outline:2px solid #f0f6fc;outline-offset:4px}'
                   'picture,img{display:block;max-width:100%;height:auto;width:100%}section{margin-top:24px}section>p{text-align:center;margin:20px 0 32px}</style>'
                   + body + '</html>\n')
        (directory / "index.html").write_text(preview, encoding="utf-8", newline="\n")
    print(f"{'Checked' if args.check else 'Generated'} {len(generated)} profile files.")


if __name__ == "__main__":
    main()
