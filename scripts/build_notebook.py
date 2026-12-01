import os
import re
import sys
import tempfile
import subprocess
import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

REPO_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


# =========================================================================
# Word OMML Native Vector Equation Builders (Cambria Math)
# =========================================================================
def m_el(tag):
    return parse_xml(f'<m:{tag} xmlns:m="{M_NS}" xmlns:w="{W_NS}"/>')


def m_r(text, style=None, sz="18"):
    """Math run inside OMML; style='p' renders upright Roman (e.g. mod, log, O)."""
    r = m_el("r")
    if style == "p":
        rPr = m_el("rPr")
        sty = m_el("sty")
        sty.set(qn("m:val"), "p")
        rPr.append(sty)
        r.append(rPr)
    wrPr = parse_xml(
        f'<w:rPr xmlns:w="{W_NS}">'
        f'<w:rFonts w:ascii="Cambria Math" w:hAnsi="Cambria Math"/>'
        f'<w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/>'
        f'</w:rPr>'
    )
    r.append(wrPr)
    t = m_el("t")
    if text.startswith(" ") or text.endswith(" "):
        t.set(qn("xml:space"), "preserve")
    t.text = text
    r.append(t)
    return r


def _to_list(x):
    return x if isinstance(x, list) else [x]


def m_wrap(nodes):
    e = m_el("e")
    for nd in _to_list(nodes):
        e.append(nd)
    return e


def m_sup(base, sup):
    el = m_el("sSup")
    el.append(m_wrap(base))
    s = m_el("sup")
    for nd in _to_list(sup):
        s.append(nd)
    el.append(s)
    return el


def m_sub(base, sub):
    el = m_el("sSub")
    el.append(m_wrap(base))
    s = m_el("sub")
    for nd in _to_list(sub):
        s.append(nd)
    el.append(s)
    return el


def m_frac(num, den):
    f = m_el("f")
    n = m_el("num")
    for nd in _to_list(num):
        n.append(nd)
    d = m_el("den")
    for nd in _to_list(den):
        d.append(nd)
    f.append(n)
    f.append(d)
    return f


def m_bar(base, pos="bot"):
    b = m_el("bar")
    pr = m_el("barPr")
    p = m_el("pos")
    p.set(qn("m:val"), pos)  # 'bot' = underbar, 'top' = overbar
    pr.append(p)
    b.append(pr)
    b.append(m_wrap(base))
    return b


def m_nary(op_chr, sub=None, sup=None, body=None):
    na = m_el("nary")
    pr = m_el("naryPr")
    c = m_el("chr")
    c.set(qn("m:val"), op_chr)
    lim = m_el("limLoc")
    lim.set(qn("m:val"), "subSup")
    pr.append(c)
    pr.append(lim)
    if sub is None:
        sh = m_el("subHide")
        sh.set(qn("m:val"), "1")
        pr.append(sh)
    if sup is None:
        ph = m_el("supHide")
        ph.set(qn("m:val"), "1")
        pr.append(ph)
    na.append(pr)
    sb = m_el("sub")
    if sub is not None:
        for nd in _to_list(sub):
            sb.append(nd)
    sp = m_el("sup")
    if sup is not None:
        for nd in _to_list(sup):
            sp.append(nd)
    na.append(sb)
    na.append(sp)
    na.append(m_wrap(body if body is not None else []))
    return na


def m_sqrt(body):
    rad = m_el("rad")
    pr = m_el("radPr")
    dh = m_el("degHide")
    dh.set(qn("m:val"), "1")
    pr.append(dh)
    rad.append(pr)
    rad.append(m_el("deg"))
    rad.append(m_wrap(body))
    return rad


def m_delim(body, beg="(", end=")"):
    d = m_el("d")
    pr = m_el("dPr")
    bc = m_el("begChr")
    bc.set(qn("m:val"), beg)
    ec = m_el("endChr")
    ec.set(qn("m:val"), end)
    pr.append(bc)
    pr.append(ec)
    d.append(pr)
    d.append(m_wrap(body))
    return d


def m_cases(rows):
    mat = m_el("m")
    for row_nodes in rows:
        mr = m_el("mr")
        for cell_nodes in row_nodes:
            mr.append(m_wrap(cell_nodes))
        mat.append(mr)
    return m_delim([mat], beg="{", end="")


def add_omath(p, nodes):
    om = m_el("oMath")
    for nd in _to_list(nodes):
        om.append(nd)
    p._p.append(om)


def add_text_run(p, text, bold=False, color=RGBColor(55, 48, 25), size=8.5, font_name="Microsoft YaHei"):
    r = p.add_run(text)
    r.font.name = font_name
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.color.rgb = color


def add_code_span(p, text):
    add_text_run(p, text, bold=False, color=RGBColor(149, 56, 0), size=8.0, font_name="Consolas")


def render_rich_formula_lines(cell, lines_fn):
    """Populate a formula cell with crisp YaHei prose + inline Consolas + vector OMML equations."""
    lines = lines_fn()
    for idx, line_builder in enumerate(lines):
        p = cell.paragraphs[0] if idx == 0 else cell.add_paragraph()
        p.paragraph_format.space_before = Pt(1 if idx > 0 else 0)
        p.paragraph_format.space_after = Pt(1 if idx < len(lines) - 1 else 0)
        p.paragraph_format.line_spacing = 1.28
        p.paragraph_format.keep_with_next = True
        line_builder(p)


# =========================================================================
# Per-Board Formula Builders (Vector OMML Equations)
# =========================================================================
def formula_euler_sieve():
    def line1(p):
        add_text_run(p, "• 欧拉函数：")
        add_omath(p, [m_r("φ(p) = p - 1")])
        add_text_run(p, "；若 ")
        add_omath(p, [m_r("p ∣ i")])
        add_text_run(p, " 则 ")
        add_omath(p, [m_r("φ(ip) = φ(i) · p")])
        add_text_run(p, "，否则 ")
        add_omath(p, [m_r("φ(ip) = φ(i)(p - 1)")])

    def line2(p):
        add_text_run(p, "• 莫比乌斯函数：")
        add_omath(p, [m_r("μ(1) = 1, μ(p) = -1")])
        add_text_run(p, "；若 ")
        add_omath(p, [m_r("p ∣ i")])
        add_text_run(p, " 则 ")
        add_omath(p, [m_r("μ(ip) = 0")])
        add_text_run(p, "，否则 ")
        add_omath(p, [m_r("μ(ip) = -μ(i)")])

    return [line1, line2]


def formula_ntt():
    def line1(p):
        add_text_run(p, "• 模数与原根：")
        add_omath(p, [m_r("MOD = 998244353,  G = 3", "p")])
        add_text_run(p, "（常见另一 NTT 模数 ")
        add_omath(p, [m_r("1004535809", "p")])
        add_text_run(p, " 亦可用原根 ")
        add_omath(p, [m_r("G = 3")])
        add_text_run(p, "）")

    def line2(p):
        add_text_run(p, "• 核心接口：")
        add_code_span(p, "mult")
        add_text_run(p, " 卷积 ")
        add_omath(p, [m_r("O", "p"), m_delim([m_r("N "), m_r("log ", "p"), m_r("N")])])
        add_text_run(p, "  |  ")
        add_code_span(p, "poly_pow")
        add_text_run(p, " ")
        add_omath(p, [m_r("O", "p"), m_delim([m_r("L "), m_r("log ", "p"), m_r("L "), m_r("log ", "p"), m_r("k")])])
        add_text_run(p, "  |  ")
        add_code_span(p, "poly_prod")
        add_text_run(p, " ")
        add_omath(p, [m_r("O", "p"), m_delim([m_r("N "), m_sup(m_r("log", "p"), m_r("2")), m_r(" N")])])

    return [line1, line2]


def formula_partition():
    def line1(p):
        add_text_run(p, "• 五边形数递推：")
        add_omath(p, [
            m_r("p(n) = "),
            m_nary("∑", [m_r("k ≥ 1")], None, [
                m_sup(m_delim([m_r("-1")]), m_r("k-1")),
                m_delim([
                    m_r("p"),
                    m_delim([m_r("n - "), m_frac([m_r("k(3k-1)")], [m_r("2")])]),
                    m_r(" + p"),
                    m_delim([m_r("n - "), m_frac([m_r("k(3k+1)")], [m_r("2")])]),
                ], "[", "]")
            ])
        ])
        add_text_run(p, "（符号规律：+ + - -）")

    def line2(p):
        add_text_run(p, "• 根号分治 DP：")
        add_omath(p, [m_r("≤ "), m_sqrt(m_r("n"))])
        add_text_run(p, " 用完全背包；")
        add_omath(p, [m_r("> "), m_sqrt(m_r("n"))])
        add_text_run(p, " 记 ")
        add_code_span(p, "g[c][j]")
        add_text_run(p, " 为恰选 ")
        add_omath(p, [m_r("c")])
        add_text_run(p, " 个大数之和为 ")
        add_omath(p, [m_r("j")])
        add_text_run(p, "（整体 ")
        add_omath(p, [m_r("+1")])
        add_text_run(p, " / 添新数 ")
        add_omath(p, [m_r("B+1")])
        add_text_run(p, "）")

    return [line1, line2]


def formula_stirling():
    def line1(p):
        add_text_run(p, "• 幂次转换：")
        add_omath(p, [
            m_sup(m_r("x"), m_r("n")),
            m_r(" = "),
            m_nary("∑", [m_r("k=0")], [m_r("n")], [
                m_delim([m_r("n, k")], "{", "}"),
                m_sup(m_r("x"), m_bar(m_r("k"), "bot")),
            ])
        ])
        add_text_run(p, "   |   上升幂：")
        add_omath(p, [
            m_sup(m_r("x"), m_bar(m_r("n"), "top")),
            m_r(" = "),
            m_nary("∑", [m_r("k=0")], [m_r("n")], [
                m_delim([m_r("n, k")], "[", "]"),
                m_sup(m_r("x"), m_r("k")),
            ])
        ])

    def line2(p):
        add_text_run(p, "• 递推公式：")
        add_omath(p, [
            m_sub(m_r("s"), m_r("1")), m_r("[i][j] = "),
            m_sub(m_r("s"), m_r("1")), m_r("[i-1][j-1] + (i-1)"),
            m_sub(m_r("s"), m_r("1")), m_r("[i-1][j]")
        ])
        add_text_run(p, "； ")
        add_omath(p, [
            m_sub(m_r("s"), m_r("2")), m_r("[i][j] = "),
            m_sub(m_r("s"), m_r("2")), m_r("[i-1][j-1] + j "),
            m_sub(m_r("s"), m_r("2")), m_r("[i-1][j]")
        ])

    def line3(p):
        add_text_run(p, "• 卷积 / 容斥通项：")
        add_omath(p, [
            m_delim([m_r("n, k")], "{", "}"),
            m_r(" = "),
            m_nary("∑", [m_r("j=0")], [m_r("k")], [
                m_frac(m_sup(m_delim([m_r("-1")]), [m_r("k-j")]), [m_delim([m_r("k-j")]), m_r("!")]),
                m_r(" · "),
                m_frac(m_sup(m_r("j"), m_r("n")), [m_r("j!")]),
            ])
        ])
        add_text_run(p, "（单行大数用板子 2 的 ")
        add_code_span(p, "NTT")
        add_text_run(p, "；单点直接 ")
        add_code_span(p, "StirlingSingle")
        add_text_run(p, " ")
        add_omath(p, [m_r("O", "p"), m_delim([m_r("k "), m_r("log ", "p"), m_r("n")])])
        add_text_run(p, "）")

    return [line1, line2, line3]


def formula_odt():
    def line1(p):
        add_text_run(p, "• 核心避坑准则：双端点切分必须 ")
        add_text_run(p, "先 split(r + 1)，再 split(l)", bold=True, color=RGBColor(207, 34, 46))
        add_text_run(p, "！否则左迭代器会因 ")
        add_code_span(p, "erase")
        add_text_run(p, " 失效导致 RE！")

    def line2(p):
        add_text_run(p, "• 结构与复杂度：")
        add_code_span(p, "set<array<ll, 3>> {l, r, v}")
        add_text_run(p, "，支持 ")
        add_code_span(p, "ll")
        add_text_run(p, " 负数权值；随机 ")
        add_code_span(p, "assign")
        add_text_run(p, " 均摊 ")
        add_omath(p, [m_r("O", "p"), m_delim([m_r("M "), m_r("log log ", "p"), m_r("N")])])

    return [line1, line2]


def formula_pst():
    def line1(p):
        add_text_run(p, "• 前缀版本差分：")
        add_code_span(p, "roots[r] - roots[l - 1]")
        add_text_run(p, "（输入数组须 ")
        add_text_run(p, "1-indexed", bold=True, color=RGBColor(9, 105, 218))
        add_text_run(p, "）；空间 ")
        add_omath(p, [m_r("O", "p"), m_delim([m_r("N "), m_r("log ", "p"), m_r("M")])])
        add_text_run(p, "，单次插/查 ")
        add_omath(p, [m_r("O", "p"), m_delim([m_r("log ", "p"), m_r("M")])])

    def line2(p):
        add_text_run(p, "• 扩展功能：值域计数 ")
        add_code_span(p, "count_range(l, r, x, y)")
        add_text_run(p, "；树上路径第 ")
        add_omath(p, [m_r("k")])
        add_text_run(p, " 小先用 ")
        add_code_span(p, "init(val)")
        add_text_run(p, "，再查 ")
        add_omath(p, [m_r("u + v - lca - fa")])

    return [line1, line2]


def formula_excrt():
    def line1(p):
        add_text_run(p, "• 方程联立：")
        add_omath(p, [
            m_r("ans", "p"), m_r(" + tM ≡ r "),
            m_delim([m_r("mod ", "p"), m_r("m")]),
            m_r("  ⇒  tM ≡ r - "), m_r("ans", "p"),
            m_r(" "), m_delim([m_r("mod ", "p"), m_r("m")]),
            m_r(",   g = "), m_r("gcd", "p"), m_delim([m_r("M, m")])
        ])

    def line2(p):
        add_text_run(p, "• 无解判定与步长：若 ")
        add_omath(p, [m_delim([m_r("r - "), m_r("ans", "p")]), m_r(" "), m_r("mod ", "p"), m_r("g ≠ 0")])
        add_text_run(p, " 则无解；步长 ")
        add_omath(p, [m_r("m / g")])
        add_text_run(p, "，中间乘法与取模全程用 ")
        add_code_span(p, "i128")
        add_text_run(p, " 防溢出！")

    return [line1, line2]


def formula_euler_power():
    def line1(p):
        add_text_run(p, "• 单点大数欧拉函数：")
        add_omath(p, [
            m_r("φ(n) = n "),
            m_nary("∏", [m_r("p ∣ n")], None, [m_frac([m_r("p - 1")], [m_r("p")])]),
        ])
        add_text_run(p, "，试除法复杂度 ")
        add_omath(p, [m_r("O", "p"), m_delim([m_sqrt(m_r("n"))])])

    def line2(p):
        add_text_run(p, "• 扩展欧拉定理（无需 ")
        add_omath(p, [m_r("gcd", "p"), m_delim([m_r("a, m")]), m_r(" = 1")])
        add_text_run(p, "）：")
        add_omath(p, [
            m_sup(m_r("a"), m_r("b")),
            m_r(" ≡ "),
            m_cases([
                [[m_sup(m_r("a"), m_r("b")), m_r(" "), m_delim([m_r("mod ", "p"), m_r("m")]), m_r(",   b < φ(m)")]],
                [[m_sup(m_r("a"), [m_delim([m_r("b "), m_r("mod ", "p"), m_r("φ(m)")]), m_r(" + φ(m)")]),
                  m_r(" "), m_delim([m_r("mod ", "p"), m_r("m")]), m_r(",   b ≥ φ(m)")]]
            ])
        ])

    return [line1, line2]


def formula_linear_basis():
    def line1(p):
        add_text_run(p, "• 异或空间性质：非空基秩为 ")
        add_omath(p, [m_r("r")])
        add_text_run(p, " 可张成 ")
        add_omath(p, [m_sup(m_r("2"), m_r("r"))])
        add_text_run(p, " 种不同值；若存在线性相关 / 含 ")
        add_omath(p, [m_r("0")])
        add_text_run(p, " 则第 ")
        add_omath(p, [m_r("1")])
        add_text_run(p, " 小为 ")
        add_omath(p, [m_r("0")])
        add_text_run(p, "，查第 ")
        add_omath(p, [m_r("k")])
        add_text_run(p, " 小先减 ")
        add_omath(p, [m_r("1")])

    def line2(p):
        add_text_run(p, "• 前缀区间查询：")
        add_code_span(p, "PrefixLinearBasis")
        add_text_run(p, " 贪心保留更靠右的原数组下标 ")
        add_code_span(p, "pos[i]")
        add_text_run(p, "，")
        add_code_span(p, "pre[r].query_max(l)")
        add_text_run(p, " 单次 ")
        add_omath(p, [m_r("O", "p"), m_delim([m_r("B")])])

    return [line1, line2]


def formula_pbds():
    def line1(p):
        add_text_run(p, "• 平衡树：")
        add_code_span(p, "order_of_key(x)")
        add_text_run(p, " 返回严格小于 ")
        add_omath(p, [m_r("x")])
        add_text_run(p, " 的元素个数；")
        add_code_span(p, "find_by_order(k)")
        add_text_run(p, " 返回 ")
        add_text_run(p, "0-indexed", bold=True, color=RGBColor(9, 105, 218))
        add_text_run(p, " 第 ")
        add_omath(p, [m_r("k")])
        add_text_run(p, " 小迭代器")

    def line2(p):
        add_text_run(p, "• 避坑清单：多重集严禁写 ")
        add_code_span(p, "less_equal<T>")
        add_text_run(p, "（改存 ")
        add_code_span(p, "{val, ++uid}")
        add_text_run(p, "）；")
        add_code_span(p, "safe_map")
        add_text_run(p, " 无 ")
        add_code_span(p, ".count()")
        add_text_run(p, "；配对堆 ")
        add_code_span(p, "join")
        add_text_run(p, " 后原堆置空")

    return [line1, line2]


BOARDS = [
    {
        "id": "1",
        "cat": "数论",
        "title": "欧拉线性筛 (素数筛 + phi & mu)",
        "complexity": "O(N) 线性",
        "formula_fn": formula_euler_sieve,
        "file": "src/math/euler_sieve.cpp",
        "keep_includes": False,
    },
    {
        "id": "2",
        "cat": "多项式",
        "title": "快速数论变换 (NTT 卷积 / 快速幂 / 分治连乘)",
        "complexity": "O(N log N) / O(N log² N)",
        "formula_fn": formula_ntt,
        "file": "src/math/ntt.cpp",
        "keep_includes": False,
    },
    {
        "id": "3",
        "cat": "组合数学",
        "title": "分拆数 (五边形数定理 + 根号分治 DP)",
        "complexity": "O(N √N)",
        "formula_fn": formula_partition,
        "file": "src/math/partition.cpp",
        "keep_includes": False,
    },
    {
        "id": "4",
        "cat": "组合数学",
        "title": "斯特林数 (O(N²) 打表 + NTT 单行 + 单点容斥)",
        "complexity": "O(N²) / O(N log N) / O(K log N)",
        "formula_fn": formula_stirling,
        "file": "src/math/stirling.cpp",
        "keep_includes": False,
    },
    {
        "id": "5",
        "cat": "数据结构",
        "title": "珂朵莉树 (ODT - Old Driver Tree)",
        "complexity": "随机 assign O(M log log N)",
        "formula_fn": formula_odt,
        "file": "src/data_structure/odt.cpp",
        "keep_includes": False,
    },
    {
        "id": "6",
        "cat": "数据结构",
        "title": "主席树 (可持久化权值线段树 / 静态 & 树上第 k 小)",
        "complexity": "空间 O(N log M), 查 O(log M)",
        "formula_fn": formula_pst,
        "file": "src/data_structure/persistent_seg_tree.cpp",
        "keep_includes": False,
    },
    {
        "id": "7",
        "cat": "数论",
        "title": "扩展中国剩余定理 (EXCRT - 不互质同余方程组)",
        "complexity": "O(N log lcm)",
        "formula_fn": formula_excrt,
        "file": "src/math/excrt.cpp",
        "keep_includes": False,
    },
    {
        "id": "8",
        "cat": "数论",
        "title": "欧拉降幂 (扩展欧拉定理) 与单点大数欧拉函数",
        "complexity": "phi O(√N), 幂 O(log exp)",
        "formula_fn": formula_euler_power,
        "file": "src/math/euler_power.cpp",
        "keep_includes": False,
    },
    {
        "id": "9",
        "cat": "线性代数",
        "title": "线性基 (Linear Basis & 前缀区间线性基)",
        "complexity": "插入/查 O(B), RREF O(B²)",
        "formula_fn": formula_linear_basis,
        "file": "src/math/linear_basis.cpp",
        "keep_includes": False,
    },
    {
        "id": "10",
        "cat": "数据结构",
        "title": "PBDS (平衡树 ordered_set / 防卡哈希 / 可并配对堆)",
        "complexity": "树 O(log N), 堆 join O(1)",
        "formula_fn": formula_pbds,
        "file": "src/data_structure/pbds.cpp",
        "keep_includes": True,
    },
]


def extract_print_code(raw_text, keep_includes=False):
    """Strip repetitive standard contest headers for clean notebook printing."""
    lines = raw_text.splitlines()
    i = 0
    while i < len(lines):
        s = lines[i].strip()
        if (
            s in ("#pragma once", "#include <bits/stdc++.h>", "using namespace std;", "")
            or s.startswith('#include "')
        ):
            i += 1
            continue
        if not keep_includes and (s.startswith("using ll =") or s.startswith("using i128 =")):
            i += 1
            continue
        break
    rem = "\n".join(lines[i:])
    rem = re.sub(r"^\s*/\*\*.*?\*/\s*", "", rem, flags=re.S)
    if keep_includes:
        out_lines = []
        skipped_first = False
        for ln in rem.splitlines():
            st = ln.strip()
            if not skipped_first and st in ("using namespace std;", "using ll = long long;"):
                continue
            if st.startswith("using namespace __gnu_pbds"):
                skipped_first = True
            out_lines.append(ln)
        rem = "\n".join(out_lines)
        rem = re.sub(r"\n/\*\*.*?\*/\s*\n", "\n\n", rem, count=1, flags=re.S)

    cleaned = []
    for ln in rem.splitlines():
        st = ln.strip()
        if st == "":
            if not cleaned or cleaned[-1].strip() == "" or cleaned[-1].rstrip().endswith("{"):
                continue
        cleaned.append(ln)
    return "\n".join(cleaned).strip()


# =========================================================================
# C++ Syntax Highlighter (GitHub Light Print-Friendly Palette)
# =========================================================================
CPP_KEYWORDS = {
    "struct", "class", "template", "typename", "using", "namespace", "const",
    "constexpr", "return", "if", "else", "for", "while", "do", "break",
    "continue", "auto", "true", "false", "nullptr", "public", "private",
    "operator", "sizeof", "move", "swap", "sort", "unique", "prev", "next",
    "lower_bound", "upper_bound", "max", "min"
}
CPP_TYPES = {
    "void", "bool", "int", "long", "unsigned", "ll", "i128", "uint64_t",
    "size_t", "char", "string", "vector", "array", "set", "tree", "null_type",
    "less", "rb_tree_tag", "gp_hash_table", "pairing_heap_tag",
    "tree_order_statistics_node_update", "__int128_t", "NTT"
}

COLOR_COMMENT = RGBColor(106, 115, 125)
COLOR_PREPROC = RGBColor(149, 56, 0)
COLOR_KEYWORD = RGBColor(180, 30, 42)
COLOR_TYPE    = RGBColor(5, 80, 174)
COLOR_STRING  = RGBColor(10, 48, 105)
COLOR_NUMBER  = RGBColor(5, 80, 174)
COLOR_DEFAULT = RGBColor(31, 35, 40)

TOKEN_RE = re.compile(
    r'(?P<STRING>"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\')'
    r'|(?P<IDENT>[A-Za-z_][A-Za-z0-9_]*)'
    r'|(?P<NUMBER>\b(?:0x[0-9A-Fa-f]+|\d+(?:\.\d+)?(?:ULL|LL|UL|L|U)?)\b)'
    r'|(?P<OTHER>\s+|.)'
)


def tokenize_cpp_lines(code):
    lines = code.splitlines()
    in_block = False
    for ln in lines:
        tokens = []
        i = 0
        n = len(ln)
        before_block = in_block
        if not in_block and ln.lstrip().startswith("#"):
            tokens.append((ln, COLOR_PREPROC, True))
            yield ln, tokens, before_block, in_block
            continue

        while i < n:
            if in_block:
                end = ln.find("*/", i)
                if end == -1:
                    tokens.append((ln[i:], COLOR_COMMENT, False))
                    i = n
                else:
                    tokens.append((ln[i:end + 2], COLOR_COMMENT, False))
                    in_block = False
                    i = end + 2
                continue

            pos = i
            while pos < n:
                if ln.startswith("//", pos):
                    tokens.append((ln[pos:], COLOR_COMMENT, False))
                    pos = n
                    break
                if ln.startswith("/*", pos):
                    in_block = True
                    end = ln.find("*/", pos + 2)
                    if end == -1:
                        tokens.append((ln[pos:], COLOR_COMMENT, False))
                        pos = n
                    else:
                        tokens.append((ln[pos:end + 2], COLOR_COMMENT, False))
                        in_block = False
                        pos = end + 2
                    break
                m = TOKEN_RE.match(ln, pos)
                if not m:
                    tokens.append((ln[pos], COLOR_DEFAULT, False))
                    pos += 1
                    continue
                kind = m.lastgroup
                val = m.group(0)
                if kind == "STRING":
                    tokens.append((val, COLOR_STRING, False))
                elif kind == "IDENT":
                    if val in CPP_KEYWORDS:
                        tokens.append((val, COLOR_KEYWORD, True))
                    elif val in CPP_TYPES:
                        tokens.append((val, COLOR_TYPE, True))
                    else:
                        tokens.append((val, COLOR_DEFAULT, False))
                elif kind == "NUMBER":
                    tokens.append((val, COLOR_NUMBER, False))
                else:
                    tokens.append((val, COLOR_DEFAULT, False))
                pos = m.end()
            i = pos
        yield ln, tokens, before_block, in_block


def compute_keep_with_next(code):
    """Compute per-line keep_with_next flags so functions & comment blocks never split across pages."""
    parsed = list(tokenize_cpp_lines(code))
    n = len(parsed)
    keep = [False] * n
    depths_after = [0] * n
    depths_before = [0] * n

    cur_depth = 0
    seen_method_at_d1 = False
    cur_method_is_setup = False
    struct_name = ""
    for idx, (ln, tokens, before_blk, after_blk) in enumerate(parsed):
        depths_before[idx] = cur_depth
        for text, col, _ in tokens:
            if col in (COLOR_COMMENT, COLOR_STRING, COLOR_PREPROC):
                continue
            for ch in text:
                if ch == "{":
                    cur_depth += 1
                elif ch == "}":
                    cur_depth = max(0, cur_depth - 1)
        depths_after[idx] = cur_depth

    for idx in range(n - 1):
        ln, _, before_blk, after_blk = parsed[idx]
        st = ln.strip()
        next_st = parsed[idx + 1][0].strip()

        if depths_before[idx] == 0:
            seen_method_at_d1 = False
            cur_method_is_setup = False
            m_st = re.match(r"struct\s+([A-Za-z_][A-Za-z0-9_]*)", st)
            if m_st:
                struct_name = m_st.group(1)

        if depths_before[idx] == 1 and depths_after[idx] >= 2:
            cur_method_is_setup = bool(
                st.startswith("struct ")
                or st.startswith("void clear(")
                or (struct_name and re.match(rf"^{struct_name}\s*\(", st))
            )

        # Keep multi-line block comments (including blank lines inside /* ... */) intact
        if after_blk:
            keep[idx] = True
            continue

        # Never split inside a function/method body
        if depths_after[idx] >= 2:
            keep[idx] = True
            continue

        if st == "":
            if depths_before[idx] == 1 and not seen_method_at_d1:
                keep[idx] = True
            elif next_st == "};":
                keep[idx] = True
            else:
                keep[idx] = False
            continue

        # Attach struct fields + constructors + clear() to first real method
        if depths_before[idx] >= 2 and depths_after[idx] == 1:
            if cur_method_is_setup:
                keep[idx] = True
                continue
            seen_method_at_d1 = True
        elif depths_before[idx] == 1 and depths_after[idx] == 1 and "{" in st and "}" in st:
            is_setup_1line = (
                st.startswith("void clear(")
                or (struct_name and re.match(rf"^{struct_name}\s*\(", st))
            )
            if is_setup_1line:
                keep[idx] = True
                continue
            seen_method_at_d1 = True

        if st.startswith("//") or st.endswith("*/"):
            if next_st != "":
                keep[idx] = True
                continue

        if st.startswith("template") or st.startswith("using ") or st.startswith("#include"):
            if next_st != "":
                keep[idx] = True
                continue

        if depths_before[idx] == 0 and depths_after[idx] >= 1:
            keep[idx] = True
            continue

        if depths_before[idx] == 1 and not seen_method_at_d1:
            keep[idx] = True
            continue

        if next_st == "};":
            keep[idx] = True
            continue

    return parsed, keep


# =========================================================================
# Word XML Layout Helpers
# =========================================================================
def set_cell_background(cell, fill_hex):
    shading_elm = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading_elm)


def set_cell_margins(cell, top=60, bottom=60, left=110, right=110):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for m, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        node = OxmlElement(f"w:{m}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def set_table_width(tbl, width_inches):
    dxa = int(width_inches * 1440)
    tblPr = tbl._tbl.tblPr
    tblW = tblPr.find(qn("w:tblW"))
    if tblW is None:
        tblW = OxmlElement("w:tblW")
        tblPr.append(tblW)
    tblW.set(qn("w:w"), str(dxa))
    tblW.set(qn("w:type"), "dxa")
    tblLayout = OxmlElement("w:tblLayout")
    tblLayout.set(qn("w:type"), "fixed")
    tblPr.append(tblLayout)


def set_table_borders(tbl, top=None, bottom=None, left=None, right=None, insideH=None, insideV=None):
    tblPr = tbl._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for side, spec in [
        ("top", top), ("bottom", bottom), ("left", left),
        ("right", right), ("insideH", insideH), ("insideV", insideV)
    ]:
        el = OxmlElement(f"w:{side}")
        if spec is None:
            el.set(qn("w:val"), "none")
        else:
            val, sz, color = spec
            el.set(qn("w:val"), val)
            el.set(qn("w:sz"), str(sz))
            el.set(qn("w:space"), "0")
            el.set(qn("w:color"), color)
        borders.append(el)
    tblPr.append(borders)


def set_row_cant_split(row):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))


def set_row_header(row):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:tblHeader"))


def set_p_bottom_border(p, sz=8, color="0969DA"):
    pPr = p._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    btm = OxmlElement("w:bottom")
    btm.set(qn("w:val"), "single")
    btm.set(qn("w:sz"), str(sz))
    btm.set(qn("w:space"), "2")
    btm.set(qn("w:color"), color)
    pBdr.append(btm)
    pPr.append(pBdr)


def set_code_para_box(p, is_first=False, is_last=False):
    pPr = p._p.get_or_add_pPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="FAFBFD"/>')
    pPr.append(shd)

    pBdr = OxmlElement("w:pBdr")
    specs = {
        "left": ("single", 12, "0969DA"),
        "right": ("single", 4, "D0D7DE"),
        "top": ("single", 4, "D0D7DE") if is_first else ("none", 0, "auto"),
        "bottom": ("single", 4, "D0D7DE") if is_last else ("none", 0, "auto"),
        "between": ("none", 0, "auto"),
    }
    for side, (val, sz, color) in specs.items():
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), val)
        if val != "none":
            el.set(qn("w:sz"), str(sz))
            el.set(qn("w:space"), "4" if side in ("top", "bottom") else "6")
            el.set(qn("w:color"), color)
        pBdr.append(el)
    pPr.append(pBdr)

    p.paragraph_format.left_indent = Inches(0.06)
    p.paragraph_format.right_indent = Inches(0.06)


def add_field(p, instr, font_name="Segoe UI", font_size=8.5, bold=False, color=RGBColor(36, 41, 47)):
    r_begin = p.add_run()
    fc1 = OxmlElement("w:fldChar")
    fc1.set(qn("w:fldCharType"), "begin")
    r_begin._r.append(fc1)

    r_instr = p.add_run()
    it = OxmlElement("w:instrText")
    it.set(qn("xml:space"), "preserve")
    it.text = f" {instr} "
    r_instr._r.append(it)

    r_sep = p.add_run()
    fc2 = OxmlElement("w:fldChar")
    fc2.set(qn("w:fldCharType"), "separate")
    r_sep._r.append(fc2)

    r_val = p.add_run("?")
    r_val.font.name = font_name
    r_val.font.size = Pt(font_size)
    r_val.font.bold = bold
    r_val.font.color.rgb = color

    r_end = p.add_run()
    fc3 = OxmlElement("w:fldChar")
    fc3.set(qn("w:fldCharType"), "end")
    r_end._r.append(fc3)


def add_bookmark(p, name, bm_id):
    start = OxmlElement("w:bookmarkStart")
    start.set(qn("w:id"), str(bm_id))
    start.set(qn("w:name"), name)
    end = OxmlElement("w:bookmarkEnd")
    end.set(qn("w:id"), str(bm_id))
    p._p.insert(0, start)
    p._p.append(end)


# =========================================================================
# PDF Notebook Builder (via Temp DOCX -> Word COM -> PDF Only)
# =========================================================================
def build_pdf():
    pdf_path = os.path.join(REPO_DIR, "notebook.pdf")
    fd, tmp_docx = tempfile.mkstemp(suffix=".docx", prefix="xcpc_nb_")
    os.close(fd)

    try:
        doc = docx.Document()

        # A4 Portrait: 8.27" x 11.69", margins 0.42" L/R, 0.52" Top/Bottom => usable width 7.43"
        USABLE_W = 7.43
        sec = doc.sections[0]
        sec.page_width = Inches(8.27)
        sec.page_height = Inches(11.69)
        sec.left_margin = Inches(0.42)
        sec.right_margin = Inches(0.42)
        sec.top_margin = Inches(0.52)
        sec.bottom_margin = Inches(0.52)
        sec.header_distance = Inches(0.22)
        sec.footer_distance = Inches(0.22)
        sec.different_first_page_header_footer = True

        normal = doc.styles["Normal"]
        normal.font.name = "Segoe UI"
        normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")

        # Running Header (Pages 2+)
        hdr = sec.header
        hp0 = hdr.paragraphs[0]
        htbl = hdr.add_table(rows=1, cols=2, width=Inches(USABLE_W))
        set_table_width(htbl, USABLE_W)
        set_table_borders(htbl, bottom=("single", 4, "D0D7DE"))
        for ci, (align, text) in enumerate([
            (WD_ALIGN_PARAGRAPH.LEFT, "XCPC Team Notebook · mirai_39"),
            (WD_ALIGN_PARAGRAPH.RIGHT, "C++20 · 纯血 vector · 自闭环模板"),
        ]):
            hc = htbl.cell(0, ci)
            hc.width = Inches(USABLE_W / 2)
            set_cell_margins(hc, top=0, bottom=30, left=0, right=0)
            hp = hc.paragraphs[0]
            hp.alignment = align
            hp.paragraph_format.space_before = Pt(0)
            hp.paragraph_format.space_after = Pt(0)
            hr = hp.add_run(text)
            hr.font.name = "Segoe UI"
            hr.font.size = Pt(8)
            hr.font.color.rgb = RGBColor(87, 96, 106)
        hp0._element.getparent().remove(hp0._element)

        # Footer on ALL pages (with Page Numbers)
        for ftr in (sec.first_page_footer, sec.footer):
            fp0 = ftr.paragraphs[0]
            ftbl = ftr.add_table(rows=1, cols=2, width=Inches(USABLE_W))
            set_table_width(ftbl, USABLE_W)
            set_table_borders(ftbl, top=("single", 4, "D0D7DE"))

            fc0 = ftbl.cell(0, 0)
            fc0.width = Inches(USABLE_W * 0.6)
            set_cell_margins(fc0, top=35, bottom=0, left=0, right=0)
            p0 = fc0.paragraphs[0]
            p0.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p0.paragraph_format.space_before = Pt(0)
            p0.paragraph_format.space_after = Pt(0)
            rl = p0.add_run("mirai0914/templates · 打印即用版")
            rl.font.name = "Segoe UI"
            rl.font.size = Pt(8)
            rl.font.color.rgb = RGBColor(100, 110, 120)

            fc1 = ftbl.cell(0, 1)
            fc1.width = Inches(USABLE_W * 0.4)
            set_cell_margins(fc1, top=35, bottom=0, left=0, right=0)
            p1 = fc1.paragraphs[0]
            p1.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            p1.paragraph_format.space_before = Pt(0)
            p1.paragraph_format.space_after = Pt(0)
            add_text_run(p1, "第 ", color=RGBColor(100, 110, 120), size=8, font_name="Segoe UI")
            add_field(p1, "PAGE", font_size=8.5, bold=True, color=RGBColor(9, 105, 218))
            add_text_run(p1, " / ", color=RGBColor(100, 110, 120), size=8, font_name="Segoe UI")
            add_field(p1, "NUMPAGES", font_size=8.5, bold=True, color=RGBColor(36, 41, 47))
            add_text_run(p1, " 页", color=RGBColor(100, 110, 120), size=8, font_name="Segoe UI")

            fp0._element.getparent().remove(fp0._element)

        # -----------------------------------------------------------------
        # PAGE 1: Cover Header + Compile Quick-Ref + Exact TOC + Checklist
        # -----------------------------------------------------------------
        tp = doc.add_paragraph()
        tp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        tp.paragraph_format.space_before = Pt(4)
        tp.paragraph_format.space_after = Pt(2)
        tr = tp.add_run("XCPC Team Notebook · 个人算法板子手册")
        tr.font.name = "Segoe UI"
        tr.font.size = Pt(18)
        tr.font.bold = True
        tr.font.color.rgb = RGBColor(31, 35, 40)

        mp = doc.add_paragraph()
        mp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        mp.paragraph_format.space_after = Pt(8)
        mr = mp.add_run("维护者: mirai_39 (mirai0914)  |  目标: CCPC / ICPC 冲银  |  风格: struct 自闭环 · 纯血 vector · 零 memset")
        mr.font.name = "Segoe UI"
        mr.font.size = Pt(8.5)
        mr.font.color.rgb = RGBColor(87, 96, 106)

        q_tbl = doc.add_table(rows=1, cols=1)
        q_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        set_table_width(q_tbl, USABLE_W)
        set_table_borders(
            q_tbl,
            top=("single", 4, "D0D7DE"),
            bottom=("single", 4, "D0D7DE"),
            left=("single", 18, "CF222E"),
            right=("single", 4, "D0D7DE"),
        )
        qc = q_tbl.cell(0, 0)
        set_cell_background(qc, "F8FAFC")
        set_cell_margins(qc, top=75, bottom=75, left=120, right=120)
        qp = qc.paragraphs[0]
        qp.paragraph_format.space_before = Pt(0)
        qp.paragraph_format.space_after = Pt(0)
        qp.paragraph_format.line_spacing = 1.25

        items = [
            ("【Windows 本地深搜防爆栈】 ", True, RGBColor(207, 34, 46)),
            ("g++ -O2 -std=c++20 solve.cpp -Wl,--stack=268435456 -o solve.exe\n", False, RGBColor(31, 35, 40)),
            ("【缺省前置头文件 & 宏】     ", True, RGBColor(9, 105, 218)),
            ("#include <bits/stdc++.h>  using namespace std;  using ll = long long;  using i128 = __int128_t;\n", False, RGBColor(31, 35, 40)),
            ("【赛场快读快写模板】         ", True, RGBColor(9, 105, 218)),
            ("cin.tie(nullptr)->sync_with_stdio(false);", False, RGBColor(31, 35, 40)),
        ]
        for idx_i, (txt, bld, col) in enumerate(items):
            r = qp.add_run(txt)
            r.font.name = "Segoe UI" if idx_i % 2 == 0 else "Consolas"
            r.font.size = Pt(8.2)
            r.font.bold = bld
            r.font.color.rgb = col

        toc_h = doc.add_paragraph()
        toc_h.paragraph_format.space_before = Pt(12)
        toc_h.paragraph_format.space_after = Pt(4)
        toc_h.paragraph_format.keep_with_next = True
        set_p_bottom_border(toc_h, sz=6, color="24292F")
        thr = toc_h.add_run("目录索引 (Contents)")
        thr.font.name = "Segoe UI"
        thr.font.size = Pt(11.5)
        thr.font.bold = True
        thr.font.color.rgb = RGBColor(31, 35, 40)

        toc_tbl = doc.add_table(rows=len(BOARDS) + 1, cols=4)
        toc_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        set_table_width(toc_tbl, USABLE_W)
        set_table_borders(
            toc_tbl,
            top=("single", 6, "24292F"),
            bottom=("single", 6, "24292F"),
            insideH=("single", 4, "E5E7EB"),
        )

        col_widths = [0.55, 0.90, 5.18, 0.80]
        headers = ["#", "分类", "模板名称", "页码"]
        hdr_row = toc_tbl.rows[0]
        set_row_header(hdr_row)
        set_row_cant_split(hdr_row)
        for ci, htext in enumerate(headers):
            c = hdr_row.cells[ci]
            c.width = Inches(col_widths[ci])
            set_cell_background(c, "F1F5F9")
            set_cell_margins(c, top=55, bottom=55, left=80, right=80)
            p = c.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if ci in (0, 1, 3) else WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            r = p.add_run(htext)
            r.font.name = "Segoe UI"
            r.font.size = Pt(8.5)
            r.font.bold = True
            r.font.color.rgb = RGBColor(31, 35, 40)

        for bi, b in enumerate(BOARDS):
            row = toc_tbl.rows[bi + 1]
            set_row_cant_split(row)
            bg = "FFFFFF" if bi % 2 == 0 else "FAFBFD"
            for ci in range(4):
                c = row.cells[ci]
                c.width = Inches(col_widths[ci])
                c.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                set_cell_background(c, bg)
                set_cell_margins(c, top=48, bottom=48, left=80, right=80)
                p = c.paragraphs[0]
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.space_after = Pt(0)
                if ci in (0, 1):
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    r = p.add_run(b["id"] if ci == 0 else b["cat"])
                    r.font.name = "Segoe UI"
                    r.font.size = Pt(8.5)
                    r.font.bold = (ci == 0)
                    r.font.color.rgb = RGBColor(9, 105, 218) if ci == 0 else RGBColor(87, 96, 106)
                elif ci == 2:
                    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                    r1 = p.add_run(b["title"] + " ")
                    r1.font.name = "Segoe UI"
                    r1.font.size = Pt(8.5)
                    r1.font.bold = True
                    r1.font.color.rgb = RGBColor(31, 35, 40)
                    r2 = p.add_run(f"[{b['complexity']}]")
                    r2.font.name = "Consolas"
                    r2.font.size = Pt(7.8)
                    r2.font.color.rgb = RGBColor(106, 115, 125)
                else:
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    rp = p.add_run("P.")
                    rp.font.name = "Segoe UI"
                    rp.font.size = Pt(8.5)
                    rp.font.bold = True
                    rp.font.color.rgb = RGBColor(9, 105, 218)
                    add_field(p, f"PAGEREF board_{b['id']} \\h", font_size=8.5, bold=True, color=RGBColor(9, 105, 218))

        chk_h = doc.add_paragraph()
        chk_h.paragraph_format.space_before = Pt(14)
        chk_h.paragraph_format.space_after = Pt(4)
        chk_h.paragraph_format.keep_with_next = True
        set_p_bottom_border(chk_h, sz=6, color="24292F")
        chr_run = chk_h.add_run("赛场常见防 WA / RE / TLE 核对清单 (Checklist)")
        chr_run.font.name = "Segoe UI"
        chr_run.font.size = Pt(11)
        chr_run.font.bold = True
        chr_run.font.color.rgb = RGBColor(31, 35, 40)

        chk_tbl = doc.add_table(rows=1, cols=1)
        chk_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        set_table_width(chk_tbl, USABLE_W)
        set_table_borders(
            chk_tbl,
            top=("single", 4, "D0D7DE"),
            bottom=("single", 4, "D0D7DE"),
            left=("single", 18, "1A7F37"),
            right=("single", 4, "D0D7DE"),
        )
        cc = chk_tbl.cell(0, 0)
        set_cell_background(cc, "FAFBFD")
        set_cell_margins(cc, top=80, bottom=80, left=120, right=120)
        cp = cc.paragraphs[0]
        cp.paragraph_format.space_before = Pt(0)
        cp.paragraph_format.space_after = Pt(0)
        cp.paragraph_format.line_spacing = 1.35
        checklist = [
            "1. 多测清空安全: 严禁使用 memset 或按 MAXV 全量清零！全部按照 O(n) 历史范围定向 .assign() / .clear()。\n",
            "2. 溢出排查: 乘法超过 2e9 强转 1LL 或 (i128)；数论中间取模时刻检查负数 (x % M + M) % M。\n",
            "3. 边界检查: n = 0, n = 1, m = 1, 无解 (-1), 树成一条链 (防爆栈), 空集与 0 在线性基/幂塔中的处理。\n",
            "4. STL / PBDS: 区间删除/ODT 先 split(r + 1) 再 split(l)；PBDS ordered_set 用 0-indexed；gp_hash_table 无 .count()。\n",
            "5. 对拍习惯: WA 了先写小范围暴力生成器 + 对拍器，定位根因后再改，禁止赛场瞎猜提交吃罚时。",
        ]
        for line_t in checklist:
            cr = cp.add_run(line_t)
            cr.font.name = "Segoe UI"
            cr.font.size = Pt(8.5)
            cr.font.color.rgb = RGBColor(36, 41, 47)

        doc.add_page_break()

        # -----------------------------------------------------------------
        # BOARDS 1 .. 10
        # -----------------------------------------------------------------
        for bi, b in enumerate(BOARDS):
            hp = doc.add_paragraph()
            hp.paragraph_format.space_before = Pt(10 if bi > 0 else 0)
            hp.paragraph_format.space_after = Pt(3)
            hp.paragraph_format.keep_with_next = True
            set_p_bottom_border(hp, sz=8, color="0969DA")
            add_bookmark(hp, f"board_{b['id']}", bi + 1)

            r_num = hp.add_run(f"{b['id']}. ")
            r_num.font.name = "Segoe UI"
            r_num.font.size = Pt(11.5)
            r_num.font.bold = True
            r_num.font.color.rgb = RGBColor(9, 105, 218)

            r_title = hp.add_run(b["title"])
            r_title.font.name = "Segoe UI"
            r_title.font.size = Pt(11.5)
            r_title.font.bold = True
            r_title.font.color.rgb = RGBColor(31, 35, 40)

            r_tag = hp.add_run(f"   [{b['cat']} · {b['complexity']}]")
            r_tag.font.name = "Segoe UI"
            r_tag.font.size = Pt(8.5)
            r_tag.font.color.rgb = RGBColor(106, 115, 125)

            # Vector OMML Formula Box
            ftbl = doc.add_table(rows=1, cols=1)
            ftbl.alignment = WD_TABLE_ALIGNMENT.CENTER
            set_table_width(ftbl, USABLE_W)
            set_table_borders(
                ftbl,
                top=("single", 4, "E5E7EB"),
                bottom=("single", 4, "E5E7EB"),
                left=("single", 18, "D4A72C"),
                right=("single", 4, "E5E7EB"),
            )
            set_row_cant_split(ftbl.rows[0])
            fc = ftbl.cell(0, 0)
            set_cell_background(fc, "FFFDF5")
            set_cell_margins(fc, top=65, bottom=65, left=105, right=105)
            render_rich_formula_lines(fc, b["formula_fn"])

            sp = doc.add_paragraph()
            sp.paragraph_format.space_before = Pt(0)
            sp.paragraph_format.space_after = Pt(2)
            sp.paragraph_format.line_spacing = Pt(1)
            sp.paragraph_format.keep_with_next = True

            raw_path = os.path.join(REPO_DIR, b["file"])
            with open(raw_path, "r", encoding="utf-8") as f:
                raw_code = f.read()
            code = extract_print_code(raw_code, keep_includes=b["keep_includes"])
            parsed_lines, keep_flags = compute_keep_with_next(code)
            total_lines = len(parsed_lines)

            for li, (ln, tokens, _, _) in enumerate(parsed_lines):
                cp = doc.add_paragraph()
                cp.paragraph_format.space_before = Pt(0)
                cp.paragraph_format.space_after = Pt(0)
                cp.paragraph_format.line_spacing = 1.05
                cp.paragraph_format.keep_together = True
                if keep_flags[li]:
                    cp.paragraph_format.keep_with_next = True
                set_code_para_box(cp, is_first=(li == 0), is_last=(li == total_lines - 1))

                if not tokens:
                    r = cp.add_run(" ")
                    r.font.name = "Consolas"
                    r.font.size = Pt(7.5)
                else:
                    for text, col, bld in tokens:
                        r = cp.add_run(text)
                        r.font.name = "Consolas"
                        r.font.size = Pt(7.5)
                        r.font.bold = bld
                        r.font.color.rgb = col

        doc.save(tmp_docx)

        # Export PDF directly via Word COM (updates TOC PAGEREF & PAGE/NUMPAGES)
        ps_cmd = f"""
        $docxPath = "{tmp_docx}"
        $pdfPath = "{pdf_path}"
        try {{
            $word = New-Object -ComObject Word.Application
            $word.Visible = $false
            $word.DisplayAlerts = 0
            $doc = $word.Documents.Open($docxPath)
            $doc.Repaginate()
            $doc.Fields.Update() | Out-Null
            foreach ($sec in $doc.Sections) {{
                foreach ($hdr in $sec.Headers) {{ $hdr.Range.Fields.Update() | Out-Null }}
                foreach ($ftr in $sec.Footers) {{ $ftr.Range.Fields.Update() | Out-Null }}
            }}
            $doc.SaveAs([ref]$pdfPath, [ref]17)
            $doc.Close([ref]$false)
            $word.Quit()
            Write-Output "[OK] Generated PDF: $pdfPath"
        }} catch {{
            Write-Error $_.Exception.Message
            exit 1
        }}
        """
        res = subprocess.run(["powershell", "-ExecutionPolicy", "Bypass", "-Command", ps_cmd], capture_output=True, text=True)
        if res.stdout:
            print(res.stdout.strip())
        if res.stderr:
            print(res.stderr.strip())
        if res.returncode != 0:
            sys.exit(res.returncode)
    finally:
        if os.path.exists(tmp_docx):
            try:
                os.remove(tmp_docx)
            except OSError:
                pass


if __name__ == "__main__":
    build_pdf()
