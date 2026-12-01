import html
import json
import re
from pathlib import Path


def main() -> None:
    svg_path = Path("keymap-svg/okapia.svg")
    json_path = Path("config/okapia.json")
    unit_px = 84.0
    circle_radius = 28.0
    left_margin_px = 1.0 * unit_px  # 84px（左マージン・レイヤー見出しx座標）
    right_margin_px = 1.0 * unit_px  # 84px（右マージン）
    top_pad_px = 42.0                # タイトル・サブタイトル＋上余白
    layer_gap_px = 8.0               # レイヤー同士の隙間（最小限に詰める）
    bottom_pad_px = 16.0             # 最下部余白

    s = svg_path.read_text(encoding="utf-8")

    # 1. 4色構成（藍色ベース + オレンジ差し色）
    color_map = {
        "#f8faf7": "#162238",
        "#f3f5f2": "#162238",
        "#ecefed": "#162238",
        "#ffffff": "#223354",
        "#e8f1f2": "#223354",
        "#edf4e8": "#223354",
        "#fff4df": "#223354",
        "#1d2520": "#eef3fc",
        "#24434a": "#eef3fc",
        "#8a958d": "#eef3fc",
        "#9aa39d": "#eef3fc",
        "#6f330f": "#eef3fc",
        "#69736c": "#f97316",
        "#6e8a52": "#f97316",
        "#527a82": "#f97316",
        "#d46f2c": "#f97316",
        "#d1495b": "#f97316",
    }
    for k, v in color_map.items():
        s = s.replace(k, v).replace(k.upper(), v)

    # 2. 円形キーにも矩形キーと同じスタイルを適用
    s = re.sub(r'(\.key\s+)(rect)\b', r'\1rect, \1circle', s)
    s = re.sub(r'\b(rect)(\.key)\b', r'rect\2, circle\2', s)

    # 3. 補助文字・コンボ文字・サブタイトルの文字サイズ調整
    sizes = {
        ".key .hold, .key .matrix": "10px",
        ".combo .combo-label": "12px",
        ".module .module-type": "10px",
        ".subtitle": "12px",
    }
    for sel, val in sizes.items():
        s = re.sub(
            rf"({re.escape(sel)}\s*\{{[^}}]*?font-size:\s*)([0-9.]+px)",
            lambda m, v=val: f"{m.group(1)}{v}",
            s,
            flags=re.S,
        )

    # 4. 長いキーラベル（8文字以上）を <tspan> で2行折り返し
    pat = re.compile(r'(<text\b[^>]*class="[^"]*\btap\b[^"]*"[^>]*>)([^<]+)(</text>)')

    def split_label(txt: str) -> list[str]:
        t = txt.strip()
        if len(t) < 8:
            return [t]
        mid = len(t) // 2
        left_idx = t.rfind("_", 0, mid + 2)
        right_idx = t.find("_", max(0, mid - 2))
        if left_idx > 0:
            return [t[:left_idx], t[left_idx + 1 :]]
        if right_idx > 0:
            return [t[:right_idx], t[right_idx + 1 :]]
        return [t[:mid], t[mid:]]

    def repl_text(m: re.Match) -> str:
        open_tag, txt, close_tag = m.groups()
        parts = split_label(txt)
        if len(parts) == 1:
            return m.group(0)
        xm = re.search(r'\bx="([^"]+)"', open_tag)
        ym = re.search(r'\by="([^"]+)"', open_tag)
        x = xm.group(1) if xm else f"{unit_px / 2:g}"
        y = float(ym.group(1)) if ym else unit_px / 2
        dy_step = 11.0
        start_y = y - (dy_step * (len(parts) - 1)) / 2.0
        spans = "".join(
            f'<tspan x="{x}" y="{start_y + i * dy_step:g}">{html.escape(pt, quote=False)}</tspan>'
            for i, pt in enumerate(parts)
        )
        return f"{open_tag}{spans}{close_tag}"

    s = pat.sub(repl_text, s)

    # 5. config/okapia.json に基づく座標配置と指定7キーの円形化
    min_x = 0.0
    min_y = 0.0
    key_span_w_px = 16.5 * unit_px
    key_span_h_px = 4.0 * unit_px
    total_layers = 1

    if json_path.exists():
        data = json.loads(json_path.read_text(encoding="utf-8"))
        layout_items = data.get("layouts", {}).get("default_layout", {}).get("layout", [])
        if layout_items:
            min_x = min(float(it["x"]) for it in layout_items)
            max_x = max(float(it["x"]) for it in layout_items)
            min_y = min(float(it["y"]) for it in layout_items)
            max_y = max(float(it["y"]) for it in layout_items)

            key_span_w_px = max(unit_px, (max_x - min_x + 1.0) * unit_px)
            key_span_h_px = max(unit_px, (max_y - min_y + 1.0) * unit_px)

        layer_block_h = key_span_h_px + top_pad_px + layer_gap_px

        target_coords = {
            (0, 6),  # ANO 上
            (1, 6),  # ANO 左
            (2, 6),  # ANO 右
            (3, 6),  # ANO 下
            (4, 0),  # ANO 中央
            (3, 1),  # エンコーダプッシュボタン 1
            (3, 2),  # エンコーダプッシュボタン 2
        }
        circle_indices = {
            i
            for i, item in enumerate(layout_items)
            if (item.get("row"), item.get("col")) in target_coords
        }
        n_keys = len(layout_items)
        if n_keys > 0:
            key_groups_all = re.findall(
                r'<g\b[^>]*class="[^"]*\bkey\b[^"]*"[^>]*>.*?</g>', s, flags=re.S
            )
            total_layers = max(1, (len(key_groups_all) + n_keys - 1) // n_keys)

            key_counter = {"idx": 0}
            key_g_pat = re.compile(
                r'(<g\b[^>]*class="[^"]*\bkey\b[^"]*"[^>]*>)(.*?)(</g>)', flags=re.S
            )

            def repl_key_group(m: re.Match) -> str:
                open_g, inner, close_g = m.groups()
                idx = key_counter["idx"]
                key_counter["idx"] += 1
                layer_i = idx // n_keys
                pos_idx = idx % n_keys
                item = layout_items[pos_idx]

                # min_x が 0 以上の場合はそのまま unit_px 基準で左マージンへ合わせる
                x_offset = min_x if min_x > 0 else 0.0
                px = (float(item["x"]) - x_offset) * unit_px + (
                    left_margin_px if min_x == 0 else 0.0
                )
                py = (
                    layer_i * layer_block_h
                    + top_pad_px
                    + (float(item["y"]) - min_y) * unit_px
                )

                if re.search(r'\btransform="[^"]*"', open_g):
                    tr_m = re.search(r'\btransform="([^"]*)"', open_g)
                    tr_val = tr_m.group(1)
                    if re.search(r"translate\([^)]*\)", tr_val):
                        new_tr = re.sub(
                            r"translate\([^)]*\)",
                            f"translate({px:g} {py:g})",
                            tr_val,
                            count=1,
                        )
                    else:
                        new_tr = f"translate({px:g} {py:g}) {tr_val}".strip()
                    open_g = re.sub(
                        r'\btransform="[^"]*"', f'transform="{new_tr}"', open_g, count=1
                    )
                else:
                    open_g = open_g[:-1] + f' transform="translate({px:g} {py:g})">'

                if pos_idx in circle_indices:

                    def rect_to_circle(rm: re.Match) -> str:
                        r_attrs = rm.group(1)
                        cleaned = re.sub(
                            r'\s*\b(?:x|y|width|height|rx|ry)="[^"]*"', "", r_attrs
                        )
                        return (
                            f'<circle cx="{unit_px / 2:g}" cy="{unit_px / 2:g}" '
                            f'r="{circle_radius:g}"{cleaned}/>'
                        )

                    inner = re.sub(r"<rect\b([^>]*?)/?>", rect_to_circle, inner, count=1)

                return f"{open_g}{inner}{close_g}"

            s = key_g_pat.sub(repl_key_group, s)
    else:
        layer_block_h = key_span_h_px + top_pad_px + layer_gap_px

    # 6. レイヤータイトル・サブタイトルの位置調整
    title_pat = re.compile(
        r'(<text\b[^>]*class="[^"]*\btitle\b[^"]*"[^>]*>)(.*?)(</text>)', flags=re.S
    )
    subtitle_pat = re.compile(
        r'(<text\b[^>]*class="[^"]*\bsubtitle\b[^"]*"[^>]*>)(.*?)(</text>)', flags=re.S
    )
    title_idx = {"n": 0}
    subtitle_idx = {"n": 0}

    def set_xy(open_t: str, x_val: float, y_val: float) -> str:
        if re.search(r'\bx="[^"]*"', open_t):
            open_t = re.sub(r'\bx="[^"]*"', f'x="{x_val:g}"', open_t, count=1)
        else:
            open_t = open_t[:-1] + f' x="{x_val:g}">'
        if re.search(r'\by="[^"]*"', open_t):
            open_t = re.sub(r'\by="[^"]*"', f'y="{y_val:g}"', open_t, count=1)
        else:
            open_t = open_t[:-1] + f' y="{y_val:g}">'
        return open_t

    def fix_title(m: re.Match) -> str:
        open_t, inner_t, close_t = m.groups()
        l_num = title_idx["n"]
        title_idx["n"] += 1
        target_y = l_num * layer_block_h + 12.0
        return f"{set_xy(open_t, left_margin_px, target_y)}{inner_t}{close_t}"

    def fix_subtitle(m: re.Match) -> str:
        open_t, inner_t, close_t = m.groups()
        l_num = subtitle_idx["n"]
        subtitle_idx["n"] += 1
        target_y = l_num * layer_block_h + 27.0
        return f"{set_xy(open_t, left_margin_px, target_y)}{inner_t}{close_t}"

    s = title_pat.sub(fix_title, s)
    s = subtitle_pat.sub(fix_subtitle, s)

    # 7. viewBox / width / height の更新
    total_w = key_span_w_px + left_margin_px + right_margin_px
    total_h = total_layers * layer_block_h + bottom_pad_px

    def fix_svg_tag(m: re.Match) -> str:
        tag = m.group(0)
        if re.search(r'\bviewBox="[^"]*"', tag):
            tag = re.sub(
                r'\bviewBox="[^"]*"',
                f'viewBox="0 0 {total_w:g} {total_h:g}"',
                tag,
                count=1,
            )
        else:
            tag = tag[:-1] + f' viewBox="0 0 {total_w:g} {total_h:g}">'
        if re.search(r'\bwidth="[^"]*"', tag):
            tag = re.sub(r'\bwidth="[^"]*"', f'width="{total_w:g}"', tag, count=1)
        if re.search(r'\bheight="[^"]*"', tag):
            tag = re.sub(r'\bheight="[^"]*"', f'height="{total_h:g}"', tag, count=1)
        return tag

    s = re.sub(r"<svg\b[^>]*>", fix_svg_tag, s, count=1)

    svg_path.write_text(s, encoding="utf-8")


if __name__ == "__main__":
    main()
