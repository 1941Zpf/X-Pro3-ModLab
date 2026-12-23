// 核实原图记录，换片时不借用上一帧的窗口。
function matches(record, expected) {
  return record === undefined || (Array.isArray(record) && record.length === expected.length &&
    expected.every((n, i) => n === record[i]))
}

export function viewport(program, size) {
  if (program?.screen !== "zoom" || !program.zoom || !size) return ""
  const {width: w, height: h} = size
  const {level, remaining, levels, x, y, width, height} = program.zoom
  if (![w, h, level, remaining, levels, x, y, width, height].every(Number.isSafeInteger) ||
      h <= 0 || h > w || w > 6240 || h > 4160 ||
      level <= 0 || level > 255 || remaining < 0 || remaining > 255 || levels !== level + remaining ||
      x < 0 || y < 0 || width <= 0 || height <= 0 || x + width > w || y + height > h ||
      (width === w && height === h) || !matches(program.size, [w, h]) ||
      !matches(program.box, [x, y, x + width, y + height])) return ""

  // 原图和窗口共用一次等比变换。方形、宽幅照片的窗口可以与原图比例不同。
  const fit = Math.min(252 / w, 168 / h)
  const left = 1118 - w * fit / 2
  const top = 762 - h * fit
  // 使用原图宽度计算放大倍数。
  const ratio = (w / width).toFixed(2)
  const label = `回放放大第 ${level} 级，共 ${levels} 级，横向相对全图约 ${ratio} 倍，原图 ${w} × ${h}，窗口左上角 ${x}、${y}，宽 ${width}，高 ${height}`
  return `<svg class="album-viewport" viewBox="0 0 1280 960" preserveAspectRatio="xMidYMid meet"
    role="img" aria-label="${label}" focusable="false" pointer-events="none">
    <rect class="album-shade" x="980" y="${top - 12}" width="276" height="${852 - top}"/>
    <g transform="translate(${left} ${top}) scale(${fit})">
      <rect class="album-frame" width="${w}" height="${h}" stroke-width="${3 / fit}"/>
      <rect class="album-window" x="${x}" y="${y}" width="${width}" height="${height}" stroke-width="${5 / fit}"/>
    </g>
    <g font-size="${ratio.length > 4 || levels > 99 ? 22 : 30}">
      <text x="992" y="803">宽 ${ratio}×</text>
      <text x="1244" y="803" text-anchor="end">${level}/${levels} 级</text>
    </g>
    <rect class="album-track" x="992" y="820" width="252" height="7"/>
    <rect class="album-progress" x="992" y="820" width="${252 * level / levels}" height="7"/>
  </svg>`
}
