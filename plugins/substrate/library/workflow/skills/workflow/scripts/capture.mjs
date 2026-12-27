#!/usr/bin/env node
// Attach to a program that is already running and capture what it is doing, over the
// Chrome DevTools Protocol. Works on Node, Electron, Chrome and anything else that speaks it.
//
//   node capture.mjs cpu   (--pid N | --port P) [--seconds 5] --out hot.cpuprofile
//   node capture.mjs heap  (--pid N | --port P) --out leak.heapsnapshot
//   node capture.mjs trace (--pid N | --port P) [--seconds 5] --out trace.json
//   node capture.mjs eval  (--pid N | --port P) --expr 'code'
//
// --pid N     a Node process on this machine. Opens its inspector with SIGUSR1, and closes it after.
//             Refuses any other program, since the signal ends one that does not handle it.
// --port P    the port of an inspector or a browser started with --remote-debugging-port=P.
// --target T  a browser page whose title or URL holds T, when more than one is open.
//
// The program keeps running. Exit 0 when the capture is done, 1 when it failed or was stopped,
// 2 on wrong use, 3 when the inspector this script asked for is still open or may be. Open the files in Chrome DevTools, or parse them: all three are JSON.
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

if (typeof WebSocket === "undefined") {
  const flag = "--experimental-websocket";
  if (process.execArgv.includes(flag)) fail(1, "this Node has no WebSocket; use Node 22 or later");
  const again = spawnSync(process.execPath, [flag, ...process.argv.slice(1)], { stdio: "inherit" });
  process.exit(again.status ?? 1);
}

function fail(code, message) {
  console.error(`capture: ${message}`);
  process.exit(code);
}

const MODES = ["cpu", "heap", "trace", "eval"];
const FLAGS = ["pid", "port", "seconds", "out", "expr", "target"];
const [mode, ...rest] = process.argv.slice(2);
const opt = { seconds: "5" };
for (let i = 0; i < rest.length; i += 2) {
  const name = rest[i].replace(/^--/, "");
  if (!FLAGS.includes(name) || rest[i + 1] === undefined) fail(2, `cannot read ${rest[i]}`);
  opt[name] = rest[i + 1];
}
if (!MODES.includes(mode)) fail(2, `the first word is one of ${MODES.join(", ")}`);
if (!opt.pid === !opt.port) fail(2, "give --pid or --port, one of them");
if (mode === "eval" ? !opt.expr : !opt.out) fail(2, mode === "eval" ? "eval needs --expr" : `${mode} needs --out`);
const seconds = Number(opt.seconds);
if (!(seconds > 0)) fail(2, "--seconds is a number above 0");

const sleep = (ms) => new Promise((done) => setTimeout(done, ms));

const within = (ms, work, message) =>
  Promise.race([work, sleep(ms).then(() => { throw new Error(message); })]);

async function json(port, route) {
  const reply = await fetch(`http://127.0.0.1:${port}${route}`);
  if (!reply.ok) throw new Error(`port ${port} answered ${reply.status} for ${route}`);
  return reply.json();
}

// The inspector on port 9229, and whose it is.
async function inspector() {
  const [target] = await json(9229, "/json/list").catch(() => []);
  if (!target) return undefined;
  const session = await connect(target.webSocketDebuggerUrl);
  const asked = session.send("Runtime.evaluate", { expression: "process.pid" });
  const { result } = await within(10000, asked, "the program on port 9229 did not answer in 10 seconds");
  return { session, pid: result.value };
}

// SIGUSR1 ends a program that does not handle it, so signal only a Node that does.
function refuseUnlessNode(pid) {
  let program;
  let handles;
  if (process.platform === "linux") {
    try {
      program = fs.readlinkSync(`/proc/${pid}/exe`);
      const caught = /^SigCgt:\s*(\w+)/m.exec(fs.readFileSync(`/proc/${pid}/status`, "utf8"))[1];
      handles = Boolean(BigInt(`0x${caught}`) & (1n << 9n));
    } catch (e) {
      throw new Error(`cannot tell what process ${pid} is (${e.code ?? e.message}), so it was not signalled`);
    }
  } else {
    const ps = (field) => spawnSync("ps", ["-ww", "-o", `${field}=`, "-p", String(pid)], { encoding: "utf8" }).stdout?.trim();
    program = ps("comm");
    if (!program) throw new Error(`cannot tell what process ${pid} is, so it was not signalled`);
    handles = !ps("args").includes("--disable-sigusr1");
  }
  if (!/^(node|nodejs|electron)([-.\d].*)?( \(deleted\))?$/i.test(path.basename(program))) {
    throw new Error(`process ${pid} is ${program}, not Node, and the signal could end it, so it was not signalled`);
  }
  if (!handles) throw new Error(`process ${pid} does not handle SIGUSR1, which would end it, so it was not signalled`);
}

let signalled = false;

// SIGUSR1 opens the inspector on 9229, unless another program has the port. One that was open
// already stays open afterward.
async function openInspector(pid) {
  let found = await inspector();
  const opened = !found;
  if (opened) {
    refuseUnlessNode(pid);
    try {
      process.kill(pid, "SIGUSR1");
      signalled = true;
    } catch (e) {
      throw new Error(`cannot signal process ${pid}: ${e.code}`);
    }
    for (let tries = 0; tries < 50 && !found; tries++) {
      await sleep(100);
      found = await inspector();
    }
  }
  if (!found) throw new Error(`process ${pid} opened no inspector on port 9229 in 5 seconds`);
  if (found.pid !== pid) throw new Error(`port 9229 belongs to process ${found.pid}, not ${pid}; close its inspector first`);
  return { session: found.session, node: true, opened };
}

async function inspectorCloses() {
  for (let tries = 0; tries < 10; tries++) {
    await sleep(150);
    if (!(await json(9229, "/json/list").catch(() => undefined))) return true;
  }
  return false;
}

// An open inspector lets any program on the machine run code in this one, so leave none behind.
// A program in a long synchronous loop runs no timer, so there the close happens at once. Node then
// opens the port again when the loop ends, since it still holds the signal, and the timer set first
// closes that one. Its first step lets Node take the signal before the second closes.
async function closeInspector(session) {
  const evaluate = (expression) =>
    within(5000, session.send("Runtime.evaluate", { expression }), "no answer").catch(() => {});
  await evaluate(`{
    const inspector = process.getBuiltinModule("node:inspector");
    setTimeout(() => setTimeout(() => inspector.close(), 200).unref(), 1).unref();
  }`);
  if (await inspectorCloses()) return true;
  await evaluate('process.getBuiltinModule("node:inspector").close()');
  return inspectorCloses();
}

function connect(url) {
  return new Promise((ready, failed) => {
    const socket = new WebSocket(url);
    const waiting = new Map();
    const heard = new Map();
    let id = 0;
    const session = {
      send: (method, params = {}) =>
        new Promise((resolve, reject) => {
          waiting.set(++id, { resolve, reject, method });
          socket.send(JSON.stringify({ id, method, params }));
        }),
      on: (method, listener) => heard.set(method, listener),
      close: () => socket.close(),
    };
    socket.onopen = () => ready(session);
    socket.onerror = () => failed(new Error(`cannot connect to ${url}`));
    socket.onclose = () => {
      for (const w of waiting.values()) w.reject(new Error("the program closed the connection"));
    };
    socket.onmessage = ({ data }) => {
      const message = JSON.parse(data);
      if (message.id === undefined) return heard.get(message.method)?.(message.params);
      const w = waiting.get(message.id);
      waiting.delete(message.id);
      if (message.error) w.reject(new Error(`${w.method}: ${message.error.message}`));
      else w.resolve(message.result);
    };
  });
}

async function attach() {
  if (opt.pid) return openInspector(Number(opt.pid));
  const version = await json(opt.port, "/json/version");
  const node = /^node/i.test(version.Browser);
  if (mode === "trace" && !node) return { session: await connect(version.webSocketDebuggerUrl), node };
  const targets = (await json(opt.port, "/json/list")).filter((t) => node || t.type === "page");
  const found = opt.target ? targets.filter((t) => `${t.title} ${t.url}`.includes(opt.target)) : targets;
  if (found.length !== 1) {
    throw new Error(`${found.length} targets match; name one with --target: ${targets.map((t) => t.title || t.url).join(" | ")}`);
  }
  return { session: await connect(found[0].webSocketDebuggerUrl), node };
}

async function cpu({ session }) {
  await session.send("Profiler.enable");
  await session.send("Profiler.start");
  // Code V8 optimized before the profile began reports its time under the function it was inlined
  // into. Turning coverage on discards that code, so it is optimized again with the profile on.
  await session.send("Profiler.startPreciseCoverage", { callCount: false, detailed: false });
  await session.send("Profiler.stopPreciseCoverage");
  await sleep(seconds * 1000);
  const { profile } = await session.send("Profiler.stop");
  fs.writeFileSync(opt.out, JSON.stringify(profile));
  const self = new Map();
  for (const id of profile.samples ?? []) self.set(id, (self.get(id) ?? 0) + 1);
  const top = profile.nodes.reduce((a, b) => ((self.get(b.id) ?? 0) > (self.get(a.id) ?? 0) ? b : a));
  const { functionName, url, lineNumber } = top.callFrame;
  return `hottest: ${functionName || "(anonymous)"} ${url}:${lineNumber + 1}, ${self.get(top.id) ?? 0} of ${profile.samples?.length ?? 0} samples`;
}

async function heap({ session }) {
  const file = fs.openSync(opt.out, "w");
  session.on("HeapProfiler.addHeapSnapshotChunk", ({ chunk }) => fs.writeSync(file, chunk));
  await session.send("HeapProfiler.enable");
  await session.send("HeapProfiler.takeHeapSnapshot", { reportProgress: false });
  fs.closeSync(file);
  return `${fs.statSync(opt.out).size} bytes`;
}

async function trace({ session, node }) {
  const domain = node ? "NodeTracing" : "Tracing";
  const events = [];
  session.on(`${domain}.dataCollected`, ({ value }) => events.push(...value));
  const complete = new Promise((done) => session.on(`${domain}.tracingComplete`, done));
  const categories = node ? ["node", "v8"] : ["devtools.timeline", "disabled-by-default-devtools.timeline", "blink.user_timing", "v8.execute"];
  await session.send(`${domain}.start`, { traceConfig: { includedCategories: categories } });
  await sleep(seconds * 1000);
  await session.send(node ? "NodeTracing.stop" : "Tracing.end");
  await complete;
  // Node sends its events after it says the trace is complete, so wait until they stop coming.
  for (let had = -1, tries = 0; tries < 20 && (had !== events.length || !events.length); tries++) {
    had = events.length;
    await sleep(500);
  }
  if (!events.length) throw new Error("the trace holds no events");
  fs.writeFileSync(opt.out, JSON.stringify({ traceEvents: events }));
  return `${events.length} events`;
}

async function evaluate({ session }) {
  const checked = (reply) => {
    if (reply.exceptionDetails) throw new Error(reply.exceptionDetails.exception?.description ?? reply.exceptionDetails.text);
    return reply.result;
  };
  let value = checked(await session.send("Runtime.evaluate", { expression: opt.expr }));
  if (value.subtype === "promise") value = checked(await session.send("Runtime.awaitPromise", { promiseObjectId: value.objectId }));
  if (value.objectId && value.type === "object") {
    value = checked(await session.send("Runtime.callFunctionOn", { objectId: value.objectId, functionDeclaration: "function () { return this; }", returnByValue: true }));
  }
  return JSON.stringify(value.value) ?? value.description ?? value.type;
}

const stopped = new Promise((_, reject) => {
  for (const signal of ["SIGINT", "SIGTERM", "SIGHUP"]) {
    process.on(signal, () => reject(new Error(`stopped by ${signal}`)));
  }
});
stopped.catch(() => {});

let attached;
let failure;
try {
  attached = await attach();
  const said = await Promise.race([stopped, { cpu, heap, trace, eval: evaluate }[mode](attached)]);
  console.log(mode === "eval" ? said : `${opt.out}: ${said}`);
} catch (e) {
  failure = e;
}
const closed = !attached?.opened || (await closeInspector(attached.session));
attached?.session.close();
if (failure) console.error(`capture: ${failure.message}`);
if (signalled && !attached) {
  fail(3, `process ${opt.pid} was asked to open an inspector on port 9229, and this script never attached, so the port MAY BE OPEN, or open later. Tell the user, and check it again once the program responds`);
}
if (!closed) {
  fail(3, `port 9229 of process ${opt.pid} is STILL OPEN, and any program on this machine can run code in it through that port. Tell the user; it closes when the program ends`);
}
process.exit(failure ? 1 : 0);
