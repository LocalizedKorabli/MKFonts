"""
WarWagon-KO 字体生成器 (方案 A)
基底: WarheliosKO (1024 upem, 完整 11,172 现代谚文 + 希腊文)
覆盖: ALS_Wagon (1000 upem -> 缩放至 1024 upem)

流程：
  1. 以 WarheliosKO_Medium / WarheliosKO_Bold 为基底
  2. 将 ALS_Wagon 字形与 hmtx 按 1024 / 1000 缩放
  3. 覆盖两者共有的码点（含递归复制复合字形组件），并清除被覆盖字形的旧 hinting
  4. 新增 ALS_Wagon 独有的码点（约 117 个西里尔/标点/符号）
  5. 修正 OS/2.usWeightClass（Medium=500, Bold=700）与 name 表
  6. 输出到 Releases/WarWagon-KO/fonts/

用法:
  python build_ko.py [WarheliosKO 字体目录路径]
"""

import os
import sys
import copy
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import GlyphCoordinates

WORKSPACE_DIR = os.path.dirname(os.path.abspath(__file__))
ALS_DIR = os.path.join(WORKSPACE_DIR, "base", "ALS_Wagon")
DEFAULT_WARHELIOS_KO_DIR = r"C:\Games\World_of_Warships\res_unpack\gui\fonts"
OUTPUT_DIR = os.path.join(WORKSPACE_DIR, "Releases", "WarWagon-KO", "fonts")

VARIANTS = [
    ("Medium", "WarheliosKO_Medium.ttf", "ALSWagon_Display_Regular_Unlinked.ttf", 500),
    ("Bold", "WarheliosKO_Bold.ttf", "ALSWagon_Display_Bold_Unlinked.ttf", 700),
]


def scale_glyph(glyph, glyf_table, factor):
    """按 factor 缩放单个 TrueType 字形并清除旧 hinting 指令"""
    if glyph is None:
        return
    if hasattr(glyph, "program") and glyph.program:
        glyph.program.fromBytecode(b"")
    if glyph.numberOfContours > 0:
        coords = [(int(round(x * factor)), int(round(y * factor))) for x, y in glyph.coordinates]
        glyph.coordinates = GlyphCoordinates(coords)
        glyph.recalcBounds(glyf_table)
    elif glyph.numberOfContours == -1 and hasattr(glyph, "components"):
        for comp in glyph.components:
            if hasattr(comp, "x"):
                comp.x = int(round(comp.x * factor))
            if hasattr(comp, "y"):
                comp.y = int(round(comp.y * factor))
            if hasattr(comp, "transform") and comp.transform:
                a, b, c, d, e, f = comp.transform
                comp.transform = (a, b, c, d, int(round(e * factor)), int(round(f * factor)))
        glyph.recalcBounds(glyf_table)


def copy_glyph_with_components(
    src_gn,
    dst_gn,
    glyf_src,
    hmtx_src,
    glyf_dst,
    hmtx_dst,
    glyph_order,
    existing_names,
    copied_comp_map,
    factor,
):
    """将源字形（及其引用的复合组件）复制到目标字体"""
    if src_gn not in glyf_src:
        return False

    g = copy.deepcopy(glyf_src[src_gn])

    # 若为复合字形，先递归复制其组件
    if g.numberOfContours == -1 and hasattr(g, "components"):
        for comp in g.components:
            comp_src_gn = comp.glyphName
            if comp_src_gn in copied_comp_map:
                comp.glyphName = copied_comp_map[comp_src_gn]
                continue
            comp_dst_gn = f"als_c_{comp_src_gn}"
            suffix = 1
            while comp_dst_gn in existing_names:
                comp_dst_gn = f"als_c_{comp_src_gn}_{suffix}"
                suffix += 1
            copied_comp_map[comp_src_gn] = comp_dst_gn
            glyph_order.append(comp_dst_gn)
            existing_names.add(comp_dst_gn)
            copy_glyph_with_components(
                comp_src_gn,
                comp_dst_gn,
                glyf_src,
                hmtx_src,
                glyf_dst,
                hmtx_dst,
                glyph_order,
                existing_names,
                copied_comp_map,
                factor,
            )
            comp.glyphName = comp_dst_gn

    scale_glyph(g, glyf_dst, factor)
    glyf_dst[dst_gn] = g

    if src_gn in hmtx_src.metrics:
        aw, lsb = hmtx_src.metrics[src_gn]
        hmtx_dst[dst_gn] = (int(round(aw * factor)), int(round(lsb * factor)))

    return True


def build_variant(war_dir, weight_label, war_name, als_name, target_weight):
    print(f"\n{'=' * 60}")
    print(f"生成: WarWagon-KO {weight_label}")
    print("=" * 60)

    war_path = os.path.join(war_dir, war_name)
    als_path = os.path.join(ALS_DIR, als_name)

    if not os.path.exists(war_path):
        raise FileNotFoundError(f"找不到 WarheliosKO 字体: {war_path}")
    if not os.path.exists(als_path):
        raise FileNotFoundError(f"找不到 ALS_Wagon 字体: {als_path}")

    font = TTFont(war_path)
    font_als = TTFont(als_path)

    upem_dst = font["head"].unitsPerEm
    upem_src = font_als["head"].unitsPerEm
    factor = upem_dst / upem_src

    print(f"  基底: {war_name} (upem={upem_dst}, glyphs={len(font.getGlyphOrder())})")
    print(f"  覆盖: {als_name} (upem={upem_src}, factor={factor:.4f})")

    cmap_base = font.getBestCmap()
    cmap_als = font_als.getBestCmap()
    glyf_dst = font["glyf"]
    glyf_src = font_als["glyf"]
    hmtx_dst = font["hmtx"]
    hmtx_src = font_als["hmtx"]
    glyph_order = list(font.getGlyphOrder())
    existing_names = set(glyph_order)
    cmap_tables = font["cmap"].tables
    copied_comp_map = {}

    replaced = 0
    added = 0

    for cp in sorted(cmap_als.keys()):
        als_gn = cmap_als[cp]
        if als_gn not in glyf_src:
            continue

        if cp in cmap_base:
            dst_gn = cmap_base[cp]
            if copy_glyph_with_components(
                als_gn, dst_gn,
                glyf_src, hmtx_src,
                glyf_dst, hmtx_dst,
                glyph_order, existing_names,
                copied_comp_map, factor,
            ):
                replaced += 1
        else:
            new_name = f"als_u{cp:04X}"
            if new_name in existing_names:
                continue
            glyph_order.append(new_name)
            existing_names.add(new_name)
            if copy_glyph_with_components(
                als_gn, new_name,
                glyf_src, hmtx_src,
                glyf_dst, hmtx_dst,
                glyph_order, existing_names,
                copied_comp_map, factor,
            ):
                for tbl in cmap_tables:
                    if hasattr(tbl, "cmap") and tbl.format in (4, 12):
                        if tbl.format == 4 and cp > 0xFFFF:
                            continue
                        tbl.cmap[cp] = new_name
                added += 1

    print(f"  结果: 覆盖 {replaced} + 新增 {added} (复制组件 {len(copied_comp_map)})")

    font["maxp"].numGlyphs = len(glyph_order)
    font.setGlyphOrder(glyph_order)
    font["OS/2"].usWeightClass = target_weight

    all_bmp = [cp for cp in list(cmap_base.keys()) + list(cmap_als.keys()) if cp <= 0xFFFF]
    if all_bmp:
        font["OS/2"].usFirstCharIndex = min(all_bmp)
        font["OS/2"].usLastCharIndex = max(all_bmp)

    # 更新 name 表
    for rec in font["name"].names:
        if rec.platformID == 3 and rec.langID == 0x409:
            if rec.nameID in (1, 16):
                rec.string = "WarWagon KO"
            elif rec.nameID == 4:
                rec.string = f"WarWagon KO {weight_label}"
            elif rec.nameID == 6:
                rec.string = f"WarWagonKO-{weight_label}"
            elif rec.nameID in (2, 17):
                rec.string = weight_label
            elif rec.nameID == 10:
                rec.string = "ALS Wagon + WarHelios KO."

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    out_name = f"SourceHanSansCN_WN_{weight_label}.ttf"
    out_path = os.path.join(OUTPUT_DIR, out_name)
    font.save(out_path)
    font.close()
    font_als.close()

    fv = TTFont(out_path)
    cm = fv.getBestCmap()
    hangul_cnt = sum(1 for cp in cm if 0xAC00 <= cp <= 0xD7AF)
    print(f"  保存: {out_name}")
    print(f"    glyphs={len(fv.getGlyphOrder())}, upem={fv['head'].unitsPerEm}, Hangul={hangul_cnt}, weight={fv['OS/2'].usWeightClass}")
    fv.close()


def main():
    war_dir = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_WARHELIOS_KO_DIR
    print("=" * 60)
    print("WarWagon-KO 字体生成器 (方案 A)")
    print(f"WarheliosKO 目录: {war_dir}")
    print("=" * 60)

    for weight_label, war_name, als_name, target_weight in VARIANTS:
        build_variant(war_dir, weight_label, war_name, als_name, target_weight)

    print(f"\n完成！输出目录: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
