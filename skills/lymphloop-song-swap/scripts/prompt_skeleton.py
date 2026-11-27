#!/usr/bin/env python3
"""Five-section prompt skeleton for one segment (2026-11-21: the agent writes prompts, as in lymphloop-swap-claude).

The product parts are fixed here and the agent may not change them: which images and their duty lines, the
"完全替换为…" target, the one-product count, the physics sentence, and each stage's product action (picked per shot
from references/product-rules.md). The agent fills every 【写…】 after looking at the segment's full-resolution frames.
Gemini only reports facts (source_timeline); it does not write the prompt.

  prompt_skeleton.py --product-form box_and_sachet --competitor "台面上的棕色玻璃滴剂瓶、黑色胶头滴管、滴落的液滴" \
      --stage carton_standing --stage pull_from_carton --stage sealed_flat --output RUN/prompts/S001-skeleton.txt
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

from asset_registry import PRODUCT_FORMS

IMG_ROLE = {
    'carton_views': '用于提取单个yesnap LymphLoop青绿色竖长纸盒的三维外观、颜色、正面标签、侧面竖排标志与顶盖，不采用九宫格多视图版式和白底。',
    'carton_hand_scale': '仅用于锁定单个纸盒相对成年人手掌的真实尺寸比例（盒宽撑满虎口）及手指包握盒身左右两侧的抓握方式，不采用图中的手与浅灰色背景。',
    'sealed_packet_hand': '用于未开封条包的外观（扁平青绿色长条软袋、正面白色品牌标签）和它捏在指尖时相对手指的长短宽窄，不采用图中的手与浅灰色背景。',
    'opened_packet_hand': '用于已开封条包的外观（顶端已开的短而略皱的平口、青绿袋身、白色标签）和拇指食指捏住袋身下半部的握法，不采用图中的手与浅灰色背景。',
    'screen_page_reference': '用于手机屏幕上Yesnap LymphLoop商品页的版式与画面，不采用截图边框。',
}
FORM_ZH = {
    'box': '1盒yesnap LymphLoop青绿色纸盒',
    'sachet': '1支未开封的yesnap LymphLoop青绿色条包',
    'opened_sachet': '1支已开封的yesnap LymphLoop青绿色条包',
    'sachet_and_opened_sachet': '1支yesnap LymphLoop青绿色条包（硬切前未开封、硬切后已开封）',
    'box_and_sachet': '1盒yesnap LymphLoop青绿色纸盒和1支未开封条包',
    'box_and_opened_sachet': '1盒yesnap LymphLoop青绿色纸盒和1支已开封条包',
    'screen_page': '手机屏幕上的Yesnap LymphLoop商品页',
    'box_views_only': '1盒yesnap LymphLoop青绿色纸盒',
    'box_sachet_and_opened': '1盒yesnap LymphLoop青绿色纸盒和1支青绿色条包（未开封与已开封分在不同镜头）',
    'ingredients': 'LymphLoop配方里的成分植物',
}
# Per-shot product action, one row of references/product-rules.md section 1 each.
ACTIONS = {
    'carton_standing': '1盒青绿色纸盒底面着地稳立在原物的位置，正面朝镜头',
    'carton_in_hand': '【写：哪只手（按画面左右）】五指包握纸盒左右两侧，正面朝镜头，【写：动到哪】',
    'sealed_in_fingers': '【写：哪只手】拇指和食指捏住未开封条包下半部，正面朝镜头，【写：动到哪】',
    'pull_from_carton': '纸盒顶盖已向前翻开，【写：哪只手】拇指和食指捏住一支未开封条包的顶边，沿原片手的轨迹从盒口竖直向上提出，条包正面朝镜头',
    'sealed_flat': '1支未开封条包平躺在【写：台面】上，袋身整面贴着台面，正面标志朝镜头',
    'sip_opened': '【写：哪只手】捏着已开封条包，短平口贴在下唇，合拢的双唇含住开口轻抿，头略后仰，袋身随之轻轻变扁',
    'opened_in_hand': '【写：哪只手】一直捏着已开封条包，正面朝镜头，【写：动到哪】',
    'squeeze_into_cup': '【写：哪只手】捏着已开封条包，开口朝杯口，轻挤入少量浅黄绿清液',
    'lean_opened': '【写：哪只手】把已开封条包斜靠在【写：旁边的硬物】上放下',
    'hand_over_sealed': '【写：递的人】指尖一直捏着未开封条包顶端，【写：接的人】拇指和食指捏住下半部接过',
    'screen_page': '【写：设备与手】，屏幕上是Yesnap LymphLoop商品页',
    'ingredient': '【写：成分植物的可见特征（见product-rules第4节）】',
    'no_product': '【写：画面里的人和动作】',
}
PHYSICS_CARTON = '纸盒直角硬挺不变形，正面约一个成年人手掌宽，与人物、台面同一种写实质感。'
PHYSICS_PACKET = '条包是扁平柔软的薄袋，始终在手里、平躺或靠着硬物，不自己立着。'
CN = '一二三四五六七八九十'
# 每镜大小参照（用户 2026-11-25，和 lymphloop-swap-claude 同一条）："产品在每个镜头里都是忽大忽小的……人眼看产品到底是
# 偏大还是偏小，基本都是有参照物……每个生成的镜头，都要去找当下镜头里的某个参照物"；"在当前镜头内找参照物不会是拿竞品
# 做参照物吧，要找人脸，找镜头内离产品最近的实际物体做参照物"。九视图和手持图只管正面和握法，管不住大小。
SCALE_HOLE = ('大小参照：【写：画面里有人脸就先写产品和人脸的比例，再写和离产品最近的实际物体的比例——拿在手里写手张开多大、'
              '盒比手掌宽还是窄，放在桌上写和旁边杯子手机的比例；不拿竞品或任何要移除、替换的东西比；'
              '按 references/product-rules.md“每镜大小参照”的对照表，不写厘米】。')
SCALE_KEEP = '产品在每一镜里和人脸、手、身边物件的大小关系都一样，不忽大忽小；'
# 挂参考视频时模型会沿用原片竞品容器的大小和手的张开幅度，@视频1 职责句里明说不跟。
SCALE_VIDEO = '产品的大小不沿用原片里被替换容器的大小和手的张开幅度，按事件脚本里每一镜写的大小参照来画。'
# 竞品和要移除的东西在生成画面里不存在，拿它比等于让模型照竞品的大小画。
NOT_A_REFERENCE = ('竞品', '原片', '原来', '原瓶', '被替换', '滴剂', '滴管', '滴瓶', '药瓶', '胶囊', '软糖', '片剂', '粉剂', '琥珀色')
PRODUCT_WORDS = ('纸盒', '条包')
NO_PACKAGE_STAGES = ('no_product', 'ingredient', 'screen_page')


def stage_label(i):
    return CN[i - 1] if i <= 10 else ('十' + CN[i - 11] if i < 20 else str(i))


def fixed_parts(product_form: str, competitor: str) -> list[str]:
    """Text the finished prompt must still contain verbatim (checked before submission)."""
    roles = PRODUCT_FORMS[product_form]
    parts = [f'完全替换为{FORM_ZH[product_form]}', f'完全移除原片中的{competitor}']
    if has_package(product_form):
        parts += [SCALE_VIDEO, SCALE_KEEP]
    parts += [f'@图片{i}{IMG_ROLE[role]}' for i, role in enumerate(roles, 1)]
    if product_form == 'ingredients':
        parts.remove(f'完全替换为{FORM_ZH[product_form]}')
        parts.append('完全替换为')
    if 'carton_views' in roles:
        parts.append(PHYSICS_CARTON)
    if {'sealed_packet_hand', 'opened_packet_hand'} & set(roles):
        parts.append(PHYSICS_PACKET)
    return parts


def has_package(product_form: str) -> bool:
    return product_form not in ('ingredients', 'screen_page')


def build(product_form: str, competitor: str, stages: list[str]) -> str:
    roles = PRODUCT_FORMS[product_form]
    carton = 'carton_hand_scale' in roles      # the @图片2 hand-scale sentences only when that photo is uploaded
    lines = [f'# product-form: {product_form}', f'# competitor: {competitor}', f'# stages: {",".join(stages)}',
             '# 只填【写…】；产品部分（图的职责、替换目标、数量、物理句、每阶段产品动作）不改。', '',
             '【生成目标】',
             f'复刻@视频1的【写：几个镜头的景别切换、环境、人物神态与动作节奏】，将原片中的{competitor}完全替换为{FORM_ZH[product_form]}'
             + ('，并按@图片2的手掌比例写纸盒大小与抓握。' if carton else '。'), '',
             '【参考素材职责】',
             f'@视频1用于复刻【写：人物长相服装、陈设、光线】、镜头切换机位与时机和手的运动轨迹，完全移除原片中的{competitor}及字幕。'
             + (SCALE_VIDEO if has_package(product_form) else '')]
    lines += [f'@图片{i}{IMG_ROLE[role]}' for i, role in enumerate(roles, 1)]
    physics = (PHYSICS_CARTON if 'carton_views' in roles else '') + (PHYSICS_PACKET if {'sealed_packet_hand', 'opened_packet_hand'} & set(roles) else '')
    if product_form == 'ingredients':      # target plants are named per stage by the agent (product-rules section 4)
        lines[lines.index(next(l for l in lines if l.startswith('复刻@视频1')))] = (
            f'复刻@视频1的【写：几个镜头的景别切换、环境与运镜】，将原片中的{competitor}完全替换为【写：对应的我方成分植物（product-rules第4节）】，其余植物照原片。')
    product_line = '画面里没有任何产品包装。' if product_form == 'ingredients' else f'画面里只有{FORM_ZH[product_form]}。'
    lines += ['', '【主体与关系】', f'【写：光线、场景、看得见的人和手（年龄、肤色、衣服、站位）】。{product_line}{physics}', '',
              '【事件脚本】']
    for i, stage in enumerate(stages, 1):
        lines.append(f'# 阶段{stage_label(i)} = {stage}')
        lines.append(f'阶段{stage_label(i)}：{"切至" if i > 1 else ""}【写：景别和机位】。{ACTIONS[stage]}。{SCALE_HOLE if has_package(product_form) and stage not in NO_PACKAGE_STAGES else ''}【写：人物和镜头的其余动作】。结束时【写：产品和人的终态】。')
    lines += ['', '【保持一致】', ('全程没有产品包装；' if product_form == 'ingredients' else f'全程仅{FORM_ZH[product_form]}；')
              + ('盒身尺寸与手掌比例严格匹配@图片2；' if carton else '')
              + (SCALE_KEEP if has_package(product_form) else '')
              + '人物面容服装、道具、空间方向与光线同@视频1一致；画面不显示字幕。']
    return '\n'.join(lines) + '\n'


def scale_problems(script: str, duties: str) -> list[str]:
    """Every 阶段 showing a carton or packet names an in-shot size reference (a face first, then the nearest real
    object), and never compares against the competitor or anything listed for removal."""
    errs = []
    removed = tuple(x.strip() for grp in re.findall(r'完全移除原片中的([^。]*?)(?:及字幕|。)', duties)
                    for x in re.split(r'[、，,]|和|与', grp) if len(x.strip()) >= 2)
    for label, text in re.findall(r'阶段([一二三四五六七八九十\d]+)[：:](.*?)(?=阶段[一二三四五六七八九十\d]+[：:]|\Z)', script, re.S):
        if not any(w in text for w in PRODUCT_WORDS):
            continue
        m = re.search(r'大小参照[：:]\s*([^。]*)', text)
        if not m or len(m.group(1).strip()) < 6:
            errs.append(f'阶段{label} 有产品，没写“大小参照：”——先写和人脸的比例，再写和离产品最近的实际物体（手的张开、杯子、手机等）的比例')
            continue
        bad = [w for w in NOT_A_REFERENCE + removed if w in m.group(1)]
        if bad:
            errs.append(f'阶段{label} 的大小参照拿“{bad[0]}”比：竞品和要移除、替换的东西在生成画面里不存在，不能当参照——先找人脸，再找离产品最近的实际物体')
    return errs


def strip_comments(text: str) -> str:
    return '\n'.join(line for line in text.splitlines() if not line.lstrip().startswith('#')).strip()


def check_against_skeleton(prompt: str, skeleton: str) -> None:
    """The finished prompt keeps every fixed product part and has nothing left to fill."""
    header = dict(re.findall(r'^# (product-form|competitor): (.*)$', skeleton, re.M))
    body = strip_comments(prompt)
    if '【写' in body:
        raise ValueError('prompt still has unfilled 【写…】 parts')
    missing = [part for part in fixed_parts(header['product-form'], header['competitor']) if part not in body]
    if missing:
        raise ValueError('prompt changed fixed product parts from the skeleton: ' + ' | '.join(missing))
    stages = re.findall(r'^# 阶段\S+ = (\S+)$', skeleton, re.M)
    for stage in stages:
        fixed = [chunk for chunk in re.split(r'【写[^】]*】', ACTIONS[stage]) if len(chunk.strip('，。 ')) >= 4]
        if any(chunk.strip('，。 ') not in body for chunk in fixed):
            raise ValueError(f'stage action {stage} was rewritten; keep the product action from product-rules')


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--product-form', required=True, choices=sorted(PRODUCT_FORMS))
    parser.add_argument('--competitor', required=True, help='Every competitor item visible in the segment, as it looks')
    parser.add_argument('--stage', action='append', required=True, choices=sorted(ACTIONS), help='One per shot, in order')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit(f'Refusing to overwrite {args.output}')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(build(args.product_form, args.competitor.strip('。 '), args.stage), encoding='utf-8')
    print(json.dumps({'skeleton': str(args.output.resolve()), 'stages': len(args.stage)}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
