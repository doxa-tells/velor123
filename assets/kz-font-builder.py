import sys, pathops
from fontTools.ttLib import TTFont, newTable
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.boundsPen import BoundsPen
from fontTools import subset

KZ = "ӘәҒғҚқҢңӨөҰұҮүҺһІі"

def to_truetype(font):
    if 'glyf' in font: return font
    gs = font.getGlyphSet(); order = font.getGlyphOrder(); glyf = {}
    for g in order:
        pen = TTGlyphPen(None)
        gs[g].draw(Cu2QuPen(pen, 1.0, reverse_direction=True))
        glyf[g] = pen.glyph()
    font['loca'] = newTable('loca')
    t = font['glyf'] = newTable('glyf'); t.glyphOrder = order; t.glyphs = glyf
    del font['CFF ']
    if 'VORG' in font: del font['VORG']
    font['maxp'] = newTable('maxp'); m = font['maxp']
    m.tableVersion = 0x00010000
    for a in ('maxZones','maxTwilightPoints','maxStorage','maxFunctionDefs','maxInstructionDefs','maxStackElements','maxSizeOfInstructions','maxComponentElements','maxPoints','maxContours','maxCompositePoints','maxCompositeContours','maxComponentDepth'):
        setattr(m, a, 0)
    m.maxZones = 1; m.numGlyphs = len(order)
    post = font['post']; post.formatType = 2.0; post.extraNames = []; post.mapping = {}; post.glyphOrder = order
    font['head'].glyphDataFormat = 0
    font.sfntVersion = '\x00\x01\x00\x00'
    return font

def glyph_path(sources, ch):
    for f in sources:
        cm = f.getBestCmap()
        if ord(ch) in cm:
            gn = cm[ord(ch)]; gs = f.getGlyphSet()
            p = pathops.Path(); gs[gn].draw(p.getPen(glyphSet=gs))
            return p, gs[gn].width
    raise KeyError(ch)

def bounds(p):
    b = p.bounds
    return b  # xMin,yMin,xMax,yMax

def rect(x0, y0, x1, y1):
    p = pathops.Path(); pen = p.getPen()
    pen.moveTo((x0, y0)); pen.lineTo((x0, y1)); pen.lineTo((x1, y1)); pen.lineTo((x1, y0)); pen.closePath()
    return p


from fontTools.pens.recordingPen import RecordingPen
def ink(p, y, h=2):
    """Отрезки «чернил» глифа на высоте y: [(x0,x1), ...] слева направо"""
    strip = rect(-10000, y - h, 10000, y + h)
    r = pathops.op(p, strip, pathops.PathOp.INTERSECTION)
    rec = RecordingPen(); r.draw(rec)
    segs, cur = [], []
    for op, pts in rec.value:
        if op == 'moveTo': cur = list(pts)
        elif op in ('lineTo', 'curveTo', 'qCurveTo'): cur += list(pts)
        elif op in ('closePath', 'endPath') and cur:
            xs = [pt[0] for pt in cur]; segs.append((min(xs), max(xs))); cur = []
    segs.sort(); merged = []
    for a, b in segs:
        if merged and a <= merged[-1][1] + 1: merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else: merged.append((a, b))
    return merged

def tf(p, xx, yy, dx=0, dy=0):
    q = pathops.Path(); pen = TransformPen(q.getPen(), (xx, 0, 0, yy, dx, dy)); p.draw(pen); return q

def rot180(p):
    x0, y0, x1, y1 = p.bounds
    q = pathops.Path(); pen = TransformPen(q.getPen(), (-1, 0, 0, -1, x0 + x1, y0 + y1)); p.draw(pen); return q

def union(*ps):
    out = pathops.Path()
    for p in ps: out = pathops.op(out, p, pathops.PathOp.UNION) if len(list(out.segments)) else p
    out.simplify(); return out

def build(src_paths, out_path, script=False):
    fonts = [TTFont(s) for s in src_paths]
    base = to_truetype(fonts[0])
    upm = base['head'].unitsPerEm
    H, _ = glyph_path(fonts, 'H'); cap = H.bounds[3]
    X, _ = glyph_path(fonts, 'x'); xh = X.bounds[3]
    I, _ = glyph_path(fonts, 'I'); stem = (I.bounds[2] - I.bounds[0]) if not script else upm * 0.055
    if script or stem > upm * 0.2: stem = upm * 0.06
    bar = stem * 0.82
    desc = -0.2 * cap
    new = {}
    def add(ch, path, adv):
        new[ch] = (path, adv)

    # Ғ ғ : перекладина через ножку (ищем ножку по «чернилам» на этой высоте)
    for ch, src, h in (('Ғ', 'Г', cap), ('ғ', 'г', xh)):
        p, adv = glyph_path(fonts, src); x0, y0, x1, y1 = p.bounds
        cy = h * 0.45
        seg = ink(p, cy)
        sx0, sx1 = seg[0] if seg else (x0, x0 + stem)
        ext = max(stem * 1.1, (x1 - x0) * 0.2) if not script else cap * 0.13
        shift = max(0, ext - sx0 + stem * 0.15)
        p = tf(p, 1, 1, shift); sx0 += shift; sx1 += shift
        add(ch, union(p, rect(sx0 - ext, cy - bar / 2, sx1 + ext, cy + bar / 2)), adv + shift)
    # Қ қ Ң ң : хвостик под правым штрихом у линии строки
    for ch, src in (('Қ', 'К'), ('қ', 'к'), ('Ң', 'Н'), ('ң', 'н')):
        p, adv = glyph_path(fonts, src); x0, y0, x1, y1 = p.bounds
        seg = ink(p, stem * 0.45)
        rx0, rx1 = seg[-1] if seg else (x1 - stem, x1)
        tw = min(rx1 - rx0, stem * 1.05)
        add(ch, union(p, rect(rx1 - tw, desc, rx1, stem * 0.9)), adv)
    # Ө ө : перекладина внутри овала
    for ch, src in (('Ө', 'О'), ('ө', 'о')):
        p, adv = glyph_path(fonts, src); x0, y0, x1, y1 = p.bounds
        cy = (y0 + y1) / 2
        seg = ink(p, cy)
        if len(seg) >= 2: bx0, bx1 = seg[0][0] + (seg[0][1]-seg[0][0])*0.5, seg[-1][1] - (seg[-1][1]-seg[-1][0])*0.5
        else: bx0, bx1 = x0 + stem * 0.4, x1 - stem * 0.4
        add(ch, union(p, rect(bx0, cy - bar / 2, bx1, cy + bar / 2)), adv)
    # Ү ү Ұ ұ : на основе латинской Y
    Y, yadv = glyph_path(fonts, 'Y'); yx0, yy0, yx1, yy1 = Y.bounds
    add('Ү', Y, yadv)
    sy = (xh - desc) / (yy1 - yy0); sx = 0.86
    y_small = tf(Y, sx, sy, -yx0 * sx + yx0, desc - yy0 * sy)
    add('ү', y_small, yadv * sx + (1 - sx) * 0)
    cxY = (yx0 + yx1) / 2; wY = (yx1 - yx0)
    sg = ink(Y, cap * 0.30); c = ((sg[0][0] + sg[0][1]) / 2) if len(sg) == 1 else cxY
    L = (wY * 0.27) if not script else cap * 0.14
    add('Ұ', union(Y, rect(c - L, cap * 0.30 - bar / 2, c + L, cap * 0.30 + bar / 2)), yadv)
    sx0, sy0, sx1, sy1 = y_small.bounds; cxs = (sx0 + sx1) / 2; ws = sx1 - sx0
    sg = ink(y_small, xh * 0.0); c2 = ((sg[0][0] + sg[0][1]) / 2) if len(sg) == 1 else cxs
    L2 = (ws * 0.3) if not script else cap * 0.11
    add('ұ', union(y_small, rect(c2 - L2, -bar / 2, c2 + L2, bar / 2)), yadv * sx)
    # Һ һ : на основе латинской h
    h, hadv = glyph_path(fonts, 'h'); hx0, hy0, hx1, hy1 = h.bounds
    add('һ', h, hadv)
    add('Һ', tf(h, 1.08, cap / hy1), hadv * 1.08)
    # Ә ә : перевёрнутая «е»
    e, eadv = glyph_path(fonts, 'е'); ex0, ey0, ex1, ey1 = e.bounds
    er = rot180(e)
    add('ә', er, eadv)
    sxE = 1.18; syE = cap / (ey1 - ey0)
    E = tf(er, sxE, syE, -ex0 * sxE + ex0, -ey0 * syE)
    add('Ә', E, eadv * sxE)

    # записать в шрифт
    order = base.getGlyphOrder()
    cmap_tables = [t for t in base['cmap'].tables if t.isUnicode()]
    for ch, (path, adv) in new.items():
        gname = 'uni%04X' % ord(ch)
        pen = TTGlyphPen(None); path.draw(Cu2QuPen(pen, 1.0))
        g = pen.glyph()
        if gname not in base['glyf'].glyphs: order.append(gname)
        base['glyf'][gname] = g
        g.recalcBounds(base['glyf'])
        lsb = g.xMin if hasattr(g, 'xMin') else 0
        base['hmtx'][gname] = (int(round(adv)), lsb)
        for t in cmap_tables: t.cmap[ord(ch)] = gname
    base.setGlyphOrder(order)
    base['maxp'].numGlyphs = len(order)
    if 'post' in base and base['post'].formatType == 3.0: pass
    base.save('/tmp/kz/full.ttf')
    # оставить только казахские буквы
    opts = subset.Options(); opts.flavor = 'woff2'; opts.layout_features = []; opts.notdef_outline = True
    opts.name_IDs = ['*']; opts.hinting = False
    f = TTFont('/tmp/kz/full.ttf')
    s = subset.Subsetter(opts); s.populate(unicodes=[ord(c) for c in KZ + ' ']); s.subset(f)
    f.flavor = 'woff2'; f.save(out_path)
    print('saved', out_path, 'cap', cap, 'xh', xh, 'stem', round(stem))

if __name__ == '__main__':
    out = sys.argv[1]; script = sys.argv[2] == 'script'; build(sys.argv[3:], out, script)
