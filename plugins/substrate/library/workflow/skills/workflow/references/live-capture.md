# Live capture

Use this reference when a playbook needs a signal from a program that is already running: Runtime forensics (`../playbooks/runtime-forensics.md`), or a Perf issue whose surface has no verification skill. When the project has a verification skill, it knows how to start the app and which port or pane to use.

Attach to the process the user named. A restart loses the state you came to see, so ask before you restart one you did not start, and say what a restart would lose.

## Node, Electron and Chrome

`../scripts/capture.mjs` attaches over the Chrome DevTools Protocol and leaves the program running.

| Signal | Command |
|---|---|
| CPU profile | `node capture.mjs cpu --pid <pid> --seconds 5 --out hot.cpuprofile` |
| Heap snapshot | `node capture.mjs heap --pid <pid> --out leak.heapsnapshot` |
| Trace | `node capture.mjs trace --port <port> --seconds 5 --out trace.json` |
| Run an expression in the program | `node capture.mjs eval --port <port> --expr '<code>'` |

- A Node process needs no flag at start. `--pid` opens its inspector on port 9229, and closes it when the capture ends or is interrupted. It refuses a process that is not Node, because the signal it sends ends most other programs. For an app that bundles Node under its own name, use `--port`.
- Any program on the machine can run code through an open inspector. Exit code 3 means the one the script asked for is open or may open later, such as in a program too slow to answer, so tell the user. `kill -9` on the script also leaves it open.
- A browser or an Electron window needs `--remote-debugging-port=<port>` from the start. Without it, only a restart gets you in. With several pages open, name one with `--target <title or URL>`.
- For a leak, take one snapshot, repeat the action that leaks, and take a second. A heap snapshot pauses the program and holds what was in memory, secrets included, so keep the file off any PR.
- To click and read the page as well as measure it, attach Playwright to the same port: `chromium.connectOverCDP("http://127.0.0.1:<port>")`.

## Other runtimes

| Runtime | CPU | Memory |
|---|---|---|
| Python | `py-spy record -p <pid> -d 5 -f raw -o hot.txt`, or `py-spy dump -p <pid>` for one that hangs | `memray attach <pid>`, when the program's own environment has memray |
| JVM | `jcmd <pid> JFR.start duration=5s filename=<dir>/hot.jfr` | `jcmd <pid> GC.heap_dump <dir>/leak.hprof` |
| Go with `net/http/pprof` | `go tool pprof -raw http://localhost:<port>/debug/pprof/profile?seconds=5` | the same, with `/debug/pprof/heap` |
| Native, Linux | `perf record -g -p <pid> -- sleep 5` | the program's own allocator statistics |
| Native, macOS | `sample <pid> 5 -file hot.txt` | `leaks <pid>` |

`jcmd` has the program itself write the file, so give it a full path. Attaching can need more rights than you have. When the system refuses, say which command it refused and let the user run it.

## A terminal program

A terminal program can be driven only from inside a terminal you can reach. In `tmux`, `tmux list-panes -a` finds it, `tmux capture-pane -p -t <pane>` reads the screen, and `tmux send-keys -t <pane> '<keys>' Enter` types into it. Start your own with `tmux new-session -d -s <name> '<command>'`. One that runs in a plain terminal window can still be profiled by its process id, but not typed into.
