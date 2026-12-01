git rebase --abort
mkdir -p scripts
cat <<'EOF' > scripts/customize_okapia_svg.py
import html
import json
import re
from pathlib import Path


def main() -> None:
    svg_path = Path("keymap-svg/okapia.svg")
    json_path = Path("config/okapia.json")
    unit_px = 84.0
    circle_radius = 28.0
    left_margin_px = 1.0 * unit_px  # 84px（最左キーのx位置に揃える）
    top_pad_px = 36.0               # タイトル＋サブタイトル分の最小余白
    layer_gap_px = 28.0             # レイヤー間の余白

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

    # 2. 円形キーを他キーと同じ色にする
    s = re.sub(r'(\.key\s+)(rect)\b', r'\1rect, \1circle', s)
    s = re.sub(r'\b(rect)(\.key)\b', r'rect\2, circle\2', s)

    # 3. 補助文字・コンボ文字・サブタイトル拡大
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

    # 4. 長いキーラベル（8文字以上）のみ <tspan> で2行折り返し
    pat = re.compile(r'(<text\b[^>]*class="[^"]*\btap\b[^"]*"[^>]*>)([^<]+)(</text>)')

    def split_label(txt: str):
        t = txt.strip()
        if len(t) < 8:
            return [t]
        mid = len(t) // 2
        left_idx = t.rfind("_", 0, mid + 2)
        right_idx = t.find("_", max(0, mid - 2))
        if left_idx > 0:
            return [t[:left_idx], t[left_idx + 1:]]
        if right_idx > 0:
            return [t[:right_idx], t[right_idx + 1:]]
        return [t[:mid], t[mid:]]

    def repl_text(m):
        open_tag, txt, close_tag = m.groups()
        parts = split_label(txt)
        if len(parts) == 1:
            return m.group(0)
        xm = re.search(r'\bx="([^"]+)"', open_tag)
        ym = re.search(r'\by="([^"]+)"', open_tag)
        x = xm.group(1) if xm else "42"
        y = float(ym.group(1)) if ym else 42.0
        dy_step = 11.0
        start_y = y - (dy_step * (len(parts) - 1)) / 2.0
        spans = "".join(
            f'<tspan x="{x}" y="{start_y + i * dy_step:g}">{html.escape(pt, quote=False)}</tspan>'
            for i, pt in enumerate(parts)
        )
        return f"{open_tag}{spans}{close_tag}"

    s = pat.sub(repl_text, s)

    # 5. config/okapia.json の座標反映と指定7キーの円形化
    max_x_px = 16.5 * unit_px
    max_y_units = 3.0
    layer_block_h = 4.0 * unit_px + top_pad_px + layer_gap_px
    total_layers = 1

    if json_path.exists():
        data = json.loads(json_path.read_text(encoding="utf-8"))
        layout_items = data.get("layouts", {}).get("default_layout", {}).get("layout", [])
        if layout_items:
            max_x_px = max(float(it["x"]) for it in layout_items) * unit_px + unit_px
            max_y_units = max(float(it["y"]) for it in layout_items) + 1.0
            layer_block_h = max_y_units * unit_px + top_pad_px + layer_gap_px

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
            i for i, item in enumerate(layout_items)
            if (item.get("row"), item.get("col")) in target_coords
        }
        n_keys = len(layout_items)
        if n_keys > 0:
            key_groups_all = re.findall(r'<g\b[^>]*class="[^"]*\bkey\b[^"]*"[^>]*>.*?</g>', s, flags=re.S)
            total_layers = max(1, (len(key_groups_all) + n_keys - 1) // n_keys)

            key_counter = {"idx": 0}
            key_g_pat = re.compile(r'(<g\b[^>]*class="[^"]*\bkey\b[^"]*"[^>]*>)(.*?)(</g>)', re.S)

            def repl_key_group(m):
                open_g, inner, close_g = m.groups()
                idx = key_counter["idx"]
                key_counter["idx"] += 1
                layer_i = idx // n_keys
                pos_idx = idx % n_keys
                item = layout_items[pos_idx]
                px = float(item["x"]) * unit_px
                py = layer_i * layer_block_h + top_pad_px + float(item["y"]) * unit_px

                if re.search(r'\btransform="[^"]*"', open_g):
                    tr_m = re.search(r'\btransform="([^"]*)"', open_g)
                    tr_val = tr_m.group(1)
                    if re.search(r"translate\([^)]*\)", tr_val):
                        new_tr = re.sub(r"translate\([^)]*\)", f"translate({px:g} {py:g})", tr_val, count=1)
                    else:
                        new_tr = f"translate({px:g} {py:g}) {tr_val}".strip()
                    open_g = re.sub(r'\btransform="[^"]*"', f'transform="{new_tr}"', open_g, count=1)
                else:
                    open_g = open_g[:-1] + f' transform="translate({px:g} {py:g})">'

                if pos_idx in circle_indices:
                    def rect_to_circle(rm):
                        r_attrs = rm.group(1)
                        cleaned = re.sub(r'\s*\b(?:x|y|width|height|rx|ry)="[^"]*"', "", r_attrs)
                        return f'<circle cx="{unit_px / 2:g}" cy="{unit_px / 2:g}" r="{circle_radius:g}"{cleaned}/>'

                    inner = re.sub(r'<rect\b([^>]*?)/?>', rect_to_circle, inner, count=1)

                return f"{open_g}{inner}{close_g}"

            s = key_g_pat.sub(repl_key_group, s)

    # 6. レイヤー名（class="title"）とサブタイトル（class="subtitle"）を最左キーのx位置・すぐ上に配置
    title_pat = re.compile(r'(<text\b[^>]*class="[^"]*\btitle\b[^"]*"[^>]*>)(.*?)(</text>)', re.S)
    subtitle_pat = re.compile(r'(<text\b[^>]*class="[^"]*\bsubtitle\b[^"]*"[^>]*>)(.*?)(</text>)', re.S)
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

    def fix_title(m):
        open_t, inner_t, close_t = m.groups()
        l_num = title_idx["n"]
        title_idx["n"] += 1
        target_y = l_num * layer_block_h + 4.0
        return f"{set_xy(open_t, left_margin_px, target_y)}{inner_t}{close_t}"

    def fix_subtitle(m):
        open_t, inner_t, close_t = m.groups()
        l_num = subtitle_idx["n"]
        subtitle_idx["n"] += 1
        target_y = l_num * layer_block_h + 21.0
        return f"{set_xy(open_t, left_margin_px, target_y)}{inner_t}{close_t}"

    s = title_pat.sub(fix_title, s)
    s = subtitle_pat.sub(fix_subtitle, s)

    # 7. 左右等間隔の余白と、全レイヤーが収まる viewBox / svg サイズ調整
    right_margin_px = 1.0 * unit_px
    total_w = max_x_px + right_margin_px
    total_h = total_layers * layer_block_h + 8.0

    def fix_svg_tag(m):
        tag = m.group(0)
        if re.search(r'\bviewBox="[^"]*"', tag):
            tag = re.sub(r'\bviewBox="[^"]*"', f'viewBox="0 0 {total_w:g} {total_h:g}"', tag, count=1)
        else:
            tag = tag[:-1] + f' viewBox="0 0 {total_w:g} {total_h:g}">'
        if re.search(r'\bwidth="[^"]*"', tag):
            tag = re.sub(r'\bwidth="[^"]*"', f'width="{total_w:g}"', tag, count=1)
        if re.search(r'\bheight="[^"]*"', tag):
            tag = re.sub(r'\bheight="[^"]*"', f'height="{total_h:g}"', tag, count=1)
        return tag

    s = re.sub(r'<svg\b[^>]*>', fix_svg_tag, s, count=1)

    svg_path.write_text(s, encoding="utf-8")


if __name__ == "__main__":
    main()
EOF
python3 -m py_compile scripts/customize_okapia_svg.py
