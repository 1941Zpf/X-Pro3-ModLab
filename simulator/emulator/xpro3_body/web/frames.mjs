// A subject can change while a response or an image decode is in flight.
// The session is part of the identity, even for a shared or repeated URL.
export function frameLoader(lab, io = globalThis) {
  const { $ } = lab
  const mounted = new Map()
  function image(id, path, onload=null, subject="") {
    const prev = mounted.get(id)
    const session = lab.body.session
    if (prev && prev.session === session && prev.path === path && prev.subject === subject) return
    const el = $(id)
    // A changed album frame or LUT can take longer than its overlay. Never
    // display the old pixels below a new name while the image is decoding.
    const changed=prev && (prev.session!==session || prev.subject!==subject)
    const guard = path && (prev?.guard || (id==="live" && (subject==="raw" || changed || !prev?.src)) ||
      id==="sub" || (id==="inset" && changed))
    const next = {path,src:prev?.src,subject,session,guard:!!guard}
    mounted.set(id,next)
    const current = () => mounted.get(id) === next && lab.body?.session === session
    io.clearTimeout(prev?.timer)
    prev?.controller?.abort()
    const ready=()=>{
      next.guard=false
      el.removeAttribute("aria-busy")
      if (id!=="live") return
      $("visual").removeAttribute("aria-busy")
      $("visual").removeAttribute("data-loading")
    }
    if (next.guard) el.setAttribute("aria-busy","true")
    if (next.guard && id==="live") {
      $("visual").dataset.loading=subject==="raw"?"正在模拟显影…":"正在更新画面…"
      $("visual").setAttribute("aria-busy","true")
    }
    if (!path) {
      ready()
      if (next.src) io.URL.revokeObjectURL(next.src)
      next.src=null
      el.removeAttribute("src")
      return
    }
    next.timer = io.setTimeout(async () => {
      try {
        next.controller=new AbortController()
        const response = await io.fetch(path,{signal:next.controller.signal})
        if (!current()) return
        if (response.status===204) {
          // A retired render must not be cached as a successful image.
          if (next.src) io.URL.revokeObjectURL(next.src)
          el.removeAttribute("src")
          mounted.delete(id)
          ready()
          return
        }
        if (!response.ok) throw new Error((await response.json()).error)
        const blob = await response.blob()
        if (!current()) return
        next.controller=null
        if (next.src) io.URL.revokeObjectURL(next.src)
        el.src = next.src = io.URL.createObjectURL(blob)
        if (next.guard) {
          await el.decode()
          if (!current()) return
          ready()
        }
        if (onload) onload()
      } catch (e) {
        if (current()) {
          mounted.delete(id)
          if (next.src) io.URL.revokeObjectURL(next.src)
          el.removeAttribute("src")
          ready()
          if (!lab.busy) lab.error(e)
        }
      }
    }, next.guard ? 0 : id === "sub" ? 40 : 65)
  }
  function matches(id, path) {
    const prev = mounted.get(id)
    return !!prev && prev.session === lab.body.session && prev.path === path
  }
  return {image, matches}
}
