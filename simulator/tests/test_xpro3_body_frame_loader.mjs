// Node's built-in test runner. No browser, server, network, or camera needed.
import assert from "node:assert/strict"
import test from "node:test"
import {frameLoader} from "../emulator/xpro3_body/web/frames.mjs"
import {viewport} from "../emulator/xpro3_body/web/album.mjs"

function deferred() {
  let resolve, reject
  const promise = new Promise((ok, err) => { resolve = ok; reject = err })
  return {promise, resolve, reject}
}

function setup() {
  const timer = new Set(), calls = [], revoked = [], errors = []
  const nodes = new Map()
  function $(id) {
    if (!nodes.has(id)) nodes.set(id, {
      dataset: {}, attrs: {}, decode: async () => {},
      setAttribute(k, v) { this.attrs[k] = v },
      removeAttribute(k) {
        if (k === "src") delete this.src
        if (k === "data-loading") delete this.dataset.loading
        delete this.attrs[k]
      },
    })
    return nodes.get(id)
  }
  const lab = {body:{session:1}, $, error:e=>errors.push(e)}
  const io = {
    setTimeout(f) { timer.add(f); return f },
    clearTimeout(f) { timer.delete(f) },
    fetch(path, {signal}) {
      const call = {...deferred(), path, signal}
      calls.push(call)
      return call.promise // intentionally ignore abort, like a late response
    },
    URL: {createObjectURL:name=>"blob:"+name, revokeObjectURL:name=>revoked.push(name)},
  }
  const run = () => {
    const f = timer.values().next().value
    assert.ok(f)
    timer.delete(f)
    return f()
  }
  return {...frameLoader(lab, io), $, lab, run, calls, timer, revoked, errors}
}
const response = id => ({status:200, ok:true, blob:async()=>id})

test("reusing a URL in a new session never adopts a delayed response", async () => {
  const {lab, image, matches, run, calls, $, timer, errors} = setup()
  let first = 0, second = 0
  image("live", "a", () => first++, "raw")
  const a = run()
  image("live", "a", () => first++, "raw")
  assert.equal(timer.size, 0)
  lab.body = {session:2}
  assert.equal(matches("live", "a"), false)
  image("live", "a", () => second++, "raw")
  assert.equal(calls[0].signal.aborted, true)
  const b = run()
  calls[1].resolve(response("new"))
  await b
  calls[0].resolve(response("old"))
  await a
  assert.equal($("live").src, "blob:new")
  assert.equal($("visual").attrs["aria-busy"], undefined)
  assert.deepEqual([first, second, errors.length], [0, 1, 0])
})

test("a stale decode cannot clear the next loading indicator", async () => {
  const {image, run, calls, $, revoked, errors} = setup()
  const decoding = deferred(), entered = deferred()
  $("live").decode = () => { entered.resolve(); return decoding.promise }
  image("live", "a", () => assert.fail("retired"), "raw")
  const a = run()
  calls[0].resolve(response("old"))
  await entered.promise
  image("live", "b", null, "film")
  const b = run()
  decoding.reject(new Error("retired"))
  await a
  assert.equal($("visual").attrs["aria-busy"], "true")
  $("live").decode = async () => {}
  calls[1].resolve(response("new"))
  await b
  assert.deepEqual(revoked, ["blob:old"])
  assert.equal($("live").src, "blob:new")
  assert.equal(errors.length, 0)
})

test("retired panel can retry the same URL and power-off clears its pixels", async () => {
  const {image, matches, run, calls, $, revoked} = setup()
  image("sub","p")
  const a = run()
  calls[0].resolve({status:204})
  await a
  assert.equal(matches("sub","p"), false)
  image("sub","p")
  const b = run()
  calls[1].resolve(response("panel"))
  await b
  assert.equal($("sub").src,"blob:panel")
  image("sub", null)
  assert.equal($("sub").src, undefined)
  assert.deepEqual(revoked, ["blob:panel"])
})

test("a session retired during blob transfer cannot publish the result", async () => {
  const {lab, image, run, calls, $} = setup()
  const entered = deferred(), blob = deferred()
  image("live", "one")
  const first = run()
  calls[0].resolve({ok:true, status:200, blob(){ entered.resolve(); return blob.promise }})
  await entered.promise
  lab.body.session++
  blob.resolve("old")
  await first
  assert.equal($("live").src, undefined)
  image("live", "one")
  const second = run()
  calls[1].resolve(response("second"))
  await second
  assert.equal($("live").src, "blob:second")
})

test("zoom overlay rejects a stale picture size or out-of-frame rectangle", () => {
  const size = {width:6240, height:2304}
  const p = {screen:"zoom", size:[6240,2304], box:[1,2,3121,1154],
    zoom:{level:1, remaining:3, levels:4, x:1, y:2, width:3120, height:1152}}
  assert.match(viewport(p, size), /2\.00×/)
  assert.equal(viewport(p, {width:4160,height:1536}), "")
  assert.equal(viewport({...p,box:[1,2,3000,1154]}, size), "")
  assert.equal(viewport({...p,box:undefined,zoom:{...p.zoom,x:6200}}, size), "")
})
