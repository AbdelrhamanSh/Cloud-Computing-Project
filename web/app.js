const $ = id => document.getElementById(id);

/* Build elements from data. Text is never read as HTML. */
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) key in node ? node[key] = value : node.setAttribute(key, value);
  node.append(...children.filter(child => child != null));
  return node;
}
const button = (text, onclick, kind = "") => el("button", { className: "btn " + kind, type: "button", onclick }, text);

async function api(path, data = {}) {
  let response;
  try {
    response = await fetch("/api/" + path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
  } catch {
    throw new Error("The program is closed. Run python gui.py again, then refresh.");
  }
  const answer = await response.json();
  if (!response.ok) throw new Error(answer.error);
  return answer;
}

/* ---------- messages ---------- */
function show(kind, message, { command, output } = {}) {
  const pre = output ? el("pre", {}, output) : null;
  $("result").replaceChildren(el("div", { className: "result " + kind },
    el("strong", {}, message), pre,
    command ? el("details", {}, el("summary", {}, "Command used"), el("pre", {}, command)) : null,
    kind === "wait" ? null : button("Dismiss", () => $("result").replaceChildren())));
  if (pre) pre.scrollTop = pre.scrollHeight;
}

/* Run an action, lock its button, show the result, then update the page */
async function act(source, waiting, work) {
  if (source) source.disabled = true;
  show("wait", waiting);
  window.scrollTo({ top: 0 });
  try {
    const answer = await work();
    if (answer) show(answer.failed ? "bad" : "", answer.message, answer);
    else $("result").replaceChildren();
    await load();
  } catch (error) { show("bad", error.message, error.details); }
  finally { if (source) source.disabled = false; }
}

/* Follow a build or a download until it ends */
async function follow(started, waiting) {
  for (;;) {
    const job = await api("job", { id: started.job });
    const details = { command: started.command, output: job.lines.join("\n") };
    if (job.state === "done") return { message: job.message, ...details };
    if (job.state === "failed") throw Object.assign(new Error(job.message), { details });
    show("wait", waiting, details);
    await new Promise(done => setTimeout(done, 700));
  }
}

/* Ask a question. Gives {choice, values}, or null when the person cancels */
function ask(title, message, choices, fields = []) {
  return new Promise(done => {
    const dialog = $("dialog");
    dialog.returnValue = "";
    $("dialogForm").replaceChildren(
      el("h2", { style: "margin:0" }, title), message ? el("p", {}, message) : "",
      ...fields.map(field => el("label", {}, field.label, el("input", field.input))),
      el("div", { className: "bar end" },
        el("button", { className: "btn", value: "", formNoValidate: true }, "Cancel"),
        ...choices.map(([value, text, kind = ""]) => el("button", { className: "btn " + kind, value }, text))));
    dialog.onclose = () => done(dialog.returnValue
      ? { choice: dialog.returnValue, values: Object.fromEntries(new FormData($("dialogForm"))) } : null);
    dialog.showModal();
  });
}

function table(headers, rows, empty) {
  if (!rows.length) return el("p", { className: "empty" }, empty);
  return el("div", { className: "scroll" }, el("table", {},
    el("thead", {}, el("tr", {}, ...headers.map(text => el("th", { scope: "col" }, text)))),
    el("tbody", {}, ...rows.map(cells => el("tr", {}, ...cells.map(cell => cell instanceof Node && cell.tagName === "TD" ? cell : el("td", {}, cell)))))));
}
const num = value => el("td", { className: "num" }, value);
const actions = (...buttons) => el("div", { className: "bar" }, ...buttons);
const state = (on, text) => el("span", { className: "state" }, el("i", { className: "dot " + (on ? "ready" : "") }), text);
const options = (id, values) => $(id).replaceChildren(...values.map(value => el("option", { value })));
const formData = form => Object.fromEntries(new FormData(form));

/* ---------- pages ---------- */
let images = [], page = "overview", item = "", visit = 0;

const loaders = {
  async overview() {
    const [vms, containers, stats] = await Promise.allSettled([api("vms"), api("containers"), api("containers/stats")]);
    const machines = vms.status === "fulfilled" ? vms.value.vms.filter(vm => vm.running) : [];
    const boxes = containers.status === "fulfilled" ? containers.value.containers.filter(box => box.running) : [];
    const units = machines.map(vm => unit("vm/" + encodeURIComponent(vm.name), vm.name, "Virtual machine", vm.paused ? "Paused" : `${vm.cpu} CPU, ${vm.memory} MB RAM`,
      el("img", { src: screenAddress(vm.name), alt: "Screen of " + vm.name }), button("Power off", event => powerOff(event.target, vm)), vm.paused));
    for (const box of boxes) {
      const samples = stats.value?.[box.id] || [];
      units.push(unit("container/" + box.id, box.name, box.image, samples.length ? `CPU ${samples.at(-1).cpu.toFixed(1)}%` : box.status,
        sparkline(samples), button("Stop", event => stop(event.target, box))));
    }
    if (!units.length) units.push(el("div", { className: "unit blank" }, "The rack is empty. Start a ready program below, or create a virtual machine."));
    for (const result of [vms, containers]) if (result.status === "rejected") units.push(el("div", { className: "unit blank" }, result.reason.message));
    const count = (number, name) => `${number} ${name}${number === 1 ? "" : "s"}`;
    $("summary").textContent = units.length && machines.length + boxes.length ? `${count(machines.length, "machine")} and ${count(boxes.length, "container")} running` : "Nothing is running";
    $("rack").replaceChildren(...units);
  },
  async vms() {
    const data = await api("vms");
    options("isoList", data.isos); options("configList", data.configs);
    $("vmList").replaceChildren(table(["Name", "State", "Disk size", "Space used", ""], data.vms.map(vm => [
      el("a", { href: "#vm/" + encodeURIComponent(vm.name) }, vm.name), state(vm.running, vm.running ? (vm.paused ? "Paused" : "Running") : "Off"), num(vm.disk_gb + " GB"), num(vm.used_mb + " MB"),
      actions(vm.running ? button("Power off", event => powerOff(event.target, vm)) : button("Start", event => boot(event.target, vm)),
        vm.running ? null : button("Delete", event => remove(event.target, vm.name, "The virtual disk, its snapshots and everything saved on it will be deleted for good.", () => api("vms/delete", { name: vm.name })), "risk"))]),
      "No virtual machines yet. Create the first one above."));
  },
  async vm() {
    const vm = await api("vms/show", { name: item });
    options("isoList", (await api("vms")).isos);
    const send = (action, waiting) => event => act(event.target, waiting, () => api("vms/" + action, { name: vm.name }));
    $("vmTitle").textContent = vm.name;
    $("vmFacts").replaceChildren(...Object.entries({
      State: vm.running ? (vm.paused ? "Paused" : "Running") : "Off", ...(vm.running ? { "CPU cores": vm.cpu, RAM: vm.memory + " MB" } : {}),
      Disk: vm.disk_gb + " GB", "Space used": vm.used_mb + " MB" }).flatMap(([name, value]) => [el("dt", {}, name), el("dd", {}, value)]));
    $("vmControls").replaceChildren(...(vm.running ? [
      vm.paused ? button("Resume", send("resume", "Resuming"), "main") : button("Pause", send("pause", "Pausing")),
      button("Restart", async event => { if (await ask(`Restart ${vm.name}?`, "Unsaved work inside the machine will be lost.", [["yes", "Restart", "danger"]])) send("restart", "Restarting")(event); }),
      button("Shut down", send("shutdown", "Asking the system to shut down")), button("Power off", event => powerOff(event.target, vm), "risk"),
      button("Send Ctrl+Alt+Del", () => press(["ctrl", "alt", "delete"]))] : [button("Start", event => boot(event.target, vm), "main")]));
    $("vmNote").textContent = vm.running ? "Click the screen, then type. Click outside it to stop. Shut down asks the system to close; if it ignores that, use Power off." : "";
    if (!vm.running) $("screen").replaceChildren("This machine is off");
    else if (!$("screen").querySelector("img")) watchScreen(vm.name);
    const change = (action, snapshot, waiting) => () => api("snapshots/" + action, { name: vm.name, snapshot });
    $("snapshots").replaceChildren(vm.running ? el("p", { className: "note" }, "Power off the machine to save or restore a snapshot.") : el("div", {},
      table(["Name", ""], vm.snapshots.map(shot => [el("div", {}, shot.name, el("div", { className: "note" }, new Date(shot.time * 1000).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" }))),
        actions(button("Restore", async event => { if (await ask(`Restore ${shot.name}?`, "The disk goes back to that moment. Changes made after it will be lost.", [["yes", "Restore", "danger"]])) act(event.target, "Restoring", change("restore", shot.name)); }),
          button("Delete", event => remove(event.target, shot.name, "You will not be able to go back to it.", change("delete", shot.name)), "risk"))]), "A snapshot saves the disk, so you can go back to it."),
      el("div", { style: "margin-top:14px" }, button("Save a snapshot", async event => {
        const answer = await ask("Save a snapshot", "", [["yes", "Save", "main"]], [{ label: "Name", input: { name: "snapshot", required: true, maxLength: 40, value: "before changes" } }]);
        if (answer) act(event.target, "Saving the snapshot", change("create", answer.values.snapshot));
      }))));
  },
  async dockerfile() {},
  async build() { options("dockerfileList", (await api("dockerfiles")).files); },
  async images() { images = (await api("images")).images; drawImages(); },
  async containers() {
    const all = (await api("containers")).containers;
    const draw = (list, empty, buttons) => table(["Name", "Image", "Status", "Ports", ""], list.map(box =>
      [el("a", { href: "#container/" + box.id }, box.name), box.image, state(box.running, box.status), webLink(box) || box.ports, actions(...buttons(box))]), empty);
    $("runningList").replaceChildren(draw(all.filter(box => box.running), "No running containers. Run an image from the Images page.",
      box => [button("Stop", event => stop(event.target, box))]));
    $("stoppedList").replaceChildren(draw(all.filter(box => !box.running), "No stopped containers.", box => [
      button("Start", event => act(event.target, `Starting ${box.name}`, () => api("containers/start", box))),
      button("Delete", event => remove(event.target, box.name, "The container and the data inside it will be deleted for good.", () => api("containers/delete", box)), "risk")]));
  },
  async container() {
    const id = item, box = (await api("containers")).containers.find(box => box.id === id);
    if (!box) { location.hash = "containers"; return; }
    $("boxTitle").textContent = box.name;
    $("boxInfo").textContent = `${box.image}. ${box.status}.`;
    $("boxControls").replaceChildren(...[webLink(box), box.running ? button("Stop", event => stop(event.target, box))
      : button("Start", event => act(event.target, `Starting ${box.name}`, () => api("containers/start", box)), "main")].filter(Boolean));
    $("boxLive").hidden = !box.running;
    const logs = $("logs"), atEnd = logs.scrollHeight - logs.scrollTop - logs.clientHeight < 30;
    const text = (await api("containers/logs", { id })).text || "This container has not printed anything yet.";
    if (logs.textContent !== text) { logs.textContent = text; if (atEnd) logs.scrollTop = logs.scrollHeight; }
    if (!box.running) return;
    const samples = (await api("containers/stats"))[id] || [], last = samples.at(-1);
    $("cpuNow").textContent = last ? last.cpu.toFixed(1) + "%" : "Measuring";
    $("memoryNow").textContent = last ? last.memory_text : "Measuring";
    drawChart($("cpuChart"), samples, "cpu", "CPU use in percent of one core");
    drawChart($("memoryChart"), samples, "memory", "Memory use in percent of the limit");
  },
  async hub() {},
  async history() {
    $("historyList").replaceChildren(table(["Time", "Action", "Command"], (await api("history")).rows.map(row => [
      num(new Date(row.time * 1000).toLocaleTimeString("en-GB")), el("td", { className: "wide" }, el("span", { className: "state" }, el("i", { className: "dot " + (row.ok ? "ready" : "missing") }), row.ok ? row.message : "Failed: " + row.message)),
      el("code", {}, row.command)]), "Nothing yet. Actions you run will be listed here."));
  },
};

function unit(address, name, kind, detail, preview, action, paused) {
  return el("div", { className: "unit on" + (paused ? " paused" : "") }, el("i", { className: "led" }),
    el("a", { href: "#" + address }, el("b", {}, name), el("small", {}, kind)), el("span", {}, detail), el("div", { className: "preview" }, preview), action);
}
function webLink(box) {
  const port = box.running && box.ports.match(/:(\d+)->/)?.[1];
  return port ? el("a", { href: `http://localhost:${port}`, target: "_blank", rel: "noopener" }, `Open localhost:${port}`) : null;
}

/* ---------- charts ---------- */
function svg(tag, props, ...children) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(props)) node.setAttribute(key, value);
  node.append(...children);
  return node;
}
const SLOTS = 60;           /* measurements across the full width */
const topOf = values => [1, 5, 10, 25, 50, 100, 200, 400, 800, 1600, 3200].find(top => top >= Math.max(...values, 0)) ?? 6400;
function shape(values, top, width, height) {
  const points = values.map((value, index) => [width - (values.length - 1 - index) * width / (SLOTS - 1), height - value / top * height]);
  const line = points.map(([x, y], index) => `${index ? "L" : "M"}${x.toFixed(1)} ${y.toFixed(1)}`).join("");
  return { points, line, area: line ? `${line}L${width} ${height}L${points[0][0].toFixed(1)} ${height}Z` : "" };
}
function sparkline(samples) {
  const values = samples.map(sample => sample.cpu), { line, area } = shape(values, topOf(values), 176, 62);
  return svg("svg", { viewBox: "0 -5 176 72", preserveAspectRatio: "none", role: "img", "aria-label": "Recent CPU use" },
    svg("path", { d: area, fill: "#42d17f", opacity: .18 }), svg("path", { d: line, fill: "none", stroke: "#42d17f", "stroke-width": 2, "stroke-linejoin": "round" }));
}
function drawChart(holder, samples, key, title) {
  if (holder.querySelector(".tip")) return;             /* do not move it while it is being read */
  const width = Math.max(holder.clientWidth, 200) - 46, height = 135, values = samples.map(sample => sample[key]), top = topOf(values);
  const { points, line, area } = shape(values, top, width, height);
  const chart = svg("svg", { viewBox: `0 -8 ${width + 46} 170`, role: "img", "aria-label": `${title}. Now ${values.at(-1) ?? 0}%` });
  for (const part of [0, .5, 1]) {
    const y = height - part * height;
    chart.append(svg("line", { x1: 0, x2: width, y1: y, y2: y, stroke: "#c3cfd6" }), svg("text", { x: width + 7, y: y + 4 }, `${top * part}%`));
  }
  chart.append(svg("path", { d: area, fill: "#00666b", opacity: .12 }), svg("path", { d: line, fill: "none", stroke: "#00666b", "stroke-width": 2, "stroke-linejoin": "round" }));
  if (points.length) {
    chart.append(svg("circle", { cx: points.at(-1)[0], cy: points.at(-1)[1], r: 4, fill: "#00666b", stroke: "#f8fafb", "stroke-width": 2 }));
    chart.append(svg("text", { x: width, y: height + 20, "text-anchor": "end" }, "Now"));
    if (points[0][0] < width - 70) chart.append(svg("text", { x: points[0][0], y: height + 20 }, clock(samples[0].time)));
  }
  const cross = svg("line", { y1: 0, y2: height, stroke: "#15283a", visibility: "hidden" });
  chart.append(cross);
  holder.replaceChildren(chart);
  holder.onpointermove = event => {
    if (!points.length) return;
    const x = event.clientX - holder.getBoundingClientRect().left;
    let near = 0;
    points.forEach((point, index) => { if (Math.abs(point[0] - x) < Math.abs(points[near][0] - x)) near = index; });
    holder.querySelector(".tip")?.remove();
    cross.setAttribute("x1", points[near][0]); cross.setAttribute("x2", points[near][0]); cross.setAttribute("visibility", "visible");
    holder.append(el("div", { className: "tip", style: `left:${Math.min(Math.max(points[near][0], 60), width - 20)}px` }, `${values[near]}% at ${clock(samples[near].time)}`));
  };
  holder.onpointerleave = () => { holder.querySelector(".tip")?.remove(); cross.setAttribute("visibility", "hidden"); };
}
const clock = seconds => new Date(seconds * 1000).toLocaleTimeString("en-GB");

/* ---------- the screen and keyboard of a virtual machine ---------- */
const screenAddress = name => `/screen/${encodeURIComponent(name)}?${Date.now()}`;
function watchScreen(name) {
  const mine = visit, picture = el("img", { alt: "Screen of " + name });
  const next = () => { if (mine === visit) document.hidden ? setTimeout(next, 1000) : picture.src = screenAddress(name); };
  picture.onload = () => setTimeout(next, 250);
  picture.onerror = () => { if (mine === visit) { $("screen").replaceChildren("The screen is not available"); load().catch(() => {}); } };
  $("screen").replaceChildren(picture);
  next();
}
/* Browser key names -> QEMU key names */
const KEYS = { Enter: "ret", NumpadEnter: "kp_enter", Space: "spc", Backspace: "backspace", Tab: "tab", Escape: "esc", ArrowUp: "up", ArrowDown: "down", ArrowLeft: "left", ArrowRight: "right",
  Minus: "minus", Equal: "equal", BracketLeft: "bracket_left", BracketRight: "bracket_right", Semicolon: "semicolon", Quote: "apostrophe", Backquote: "grave_accent", Backslash: "backslash",
  Comma: "comma", Period: "dot", Slash: "slash", Delete: "delete", Insert: "insert", Home: "home", End: "end", PageUp: "pgup", PageDown: "pgdn", CapsLock: "caps_lock" };
const keyName = code => KEYS[code] ?? (code.match(/^Key([A-Z])$/)?.[1].toLowerCase() || code.match(/^(?:Digit)(\d)$/)?.[1] || code.match(/^F(\d+)$/)?.[0].toLowerCase());
let typing = Promise.resolve();         /* keys go one after the other, in order */
const press = keys => { const name = item; typing = typing.then(() => api("vms/keys", { name, keys })).catch(error => show("bad", error.message)); };
$("screen").onclick = () => $("screen").focus();
$("screen").onkeydown = event => {
  const key = keyName(event.code);
  if (!key || event.metaKey || !$("screen").querySelector("img")) return;
  event.preventDefault();
  press([...(event.ctrlKey ? ["ctrl"] : []), ...(event.altKey ? ["alt"] : []), ...(event.shiftKey ? ["shift"] : []), key]);
};

/* ---------- console of a container ---------- */
let folder = "";
$("consoleForm").onsubmit = async event => {
  event.preventDefault();
  const input = event.target.elements.line, line = input.value, mine = visit;
  if (!line.trim()) return;
  input.value = "";
  const text = $("consoleText"), write = words => { if (mine === visit) { text.textContent += words; text.scrollTop = text.scrollHeight; } };
  write(`${folder || ""}$ ${line}\n`);
  try {
    const answer = await api("containers/console", { id: item, name: $("boxTitle").textContent, folder: folder || ".", line });
    if (mine !== visit) return;
    folder = answer.folder; $("consoleFolder").textContent = folder;
    if (answer.output) write(answer.output + "\n");
  } catch (error) { write(error.message + "\n"); }
};

function drawImages() {
  const words = $("imageFilter").value.trim().toLowerCase();
  const list = images.filter(image => `${image.name}:${image.tag}`.toLowerCase().includes(words));
  $("imageList").replaceChildren(table(["Image", "Tag", "Size", "Created", ""], list.map(image => {
    const named = image.name !== "<none>" && image.tag !== "<none>";
    const full = named ? `${image.name}:${image.tag}` : image.id;
    return [named ? image.name : `Unnamed (${image.id})`, image.tag, num(image.size), image.created, actions(
      named ? button("Run", event => run(event.target, full)) : null,
      button("Delete", event => remove(event.target, full, "You can build it or download it again later.", () => api("images/delete", { image: full })), "risk"))];
  }), images.length ? "No local image matches this search." : "No images yet. Build one, or download one from Docker Hub."));
}

/* ---------- actions ---------- */
async function stop(source, box) {
  if (await ask(`Stop ${box.name}?`, "You can start it again from the Containers page.", [["yes", "Stop", "main"]]))
    act(source, `Stopping ${box.name}. This can take 10 seconds.`, () => api("containers/stop", box));
}
async function remove(source, name, message, work) {
  if (await ask(`Delete ${name}?`, message, [["yes", "Delete", "danger"]])) act(source, `Deleting ${name}`, work);
}
async function powerOff(source, vm) {
  if (await ask(`Power off ${vm.name}?`, "This is like pulling the plug. Shut down inside the machine first if you have unsaved work.", [["yes", "Power off", "danger"]]))
    act(source, `Powering off ${vm.name}`, () => api("vms/off", vm));
}
async function boot(source, vm) {
  const answer = await ask(`Start ${vm.name}`, "Leave the ISO empty to start from the disk.", [["yes", "Start", "main"]], [
    { label: "CPU cores", input: { name: "cpu", type: "number", min: 1, max: 64, value: 2, required: true } },
    { label: "RAM in MB", input: { name: "memory", type: "number", min: 128, max: 262144, value: 1024, required: true } },
    { label: "ISO file", input: { name: "iso", list: "isoList", placeholder: $("isoList").firstChild?.value || "" } }]);
  if (answer) act(source, `Starting ${vm.name}`, () => openVm(api("vms/boot", { name: vm.name, ...answer.values })));
}
/* After a start, go straight to the screen of the machine */
async function openVm(request) {
  const answer = await request;
  if (answer.name && !answer.question) goTo("vm/" + encodeURIComponent(answer.name));
  return answer;
}
const APPS = [["nginx", "nginx", "Web server"], ["apache", "Apache", "Web server"], ["adminer", "Adminer", "Database manager"], ["redis", "Redis", "Fast data store, no web page"]];
$("apps").replaceChildren(...APPS.map(([app, name, about]) => el("div", {}, el("div", {}, el("b", {}, name), el("small", {}, about)),
  button("Start", event => act(event.target, `Starting ${name}. The first time downloads it.`, async () => follow(await api("apps/start", { app }), `Starting ${name}`))))));
async function run(source, image) {
  const answer = await ask(`Run ${image}`, "Ports are only needed for programs you open in the browser. For nginx, use 8080 and 80.", [["yes", "Run", "main"]], [
    { label: "Port on this computer", input: { name: "host_port", type: "number", min: 1, max: 65535 } },
    { label: "Port inside the container", input: { name: "container_port", type: "number", min: 1, max: 65535 } }]);
  if (answer) act(source, `Running ${image}`, () => api("images/run", { image, ...answer.values }));
}
const pull = (source, image) => act(source, `Downloading ${image}`, async () => follow(await api("hub/pull", { image }), `Downloading ${image}`));

$("vmForm").onsubmit = event => {
  event.preventDefault();
  const data = formData(event.target);
  act(event.submitter, `Creating ${data.vm_name}`, async () => {
    const answer = await api("vms/create", data);
    if (answer.question !== "disk_exists") return openVm(answer);
    const choice = await ask(`${answer.name} already exists`, "Keep the disk to continue with what is on it, or replace it with an empty one. Replacing erases everything on it.",
      [["overwrite", "Replace disk", "danger"], ["reuse", "Keep disk", "main"]]);
    return choice && openVm(api("vms/create", { ...data, existing: choice.choice }));
  });
};
$("loadConfig").onclick = event => act(event.target, "Reading the file", async () => {
  const { config } = await api("vms/load", { path: $("configPath").value || $("configPath").placeholder });
  for (const [key, value] of Object.entries(config)) $("vmForm").elements[key].value = value;
  return { message: `Loaded the settings of ${config.vm_name}. Check them, then create the machine.` };
});

const templates = {
  python: 'FROM python:3.11-slim\nWORKDIR /app\nCOPY app.py .\nCMD ["python", "app.py"]',
  nginx: "FROM nginx:alpine\nCOPY . /usr/share/nginx/html\nEXPOSE 80",
  node: 'FROM node:22-alpine\nWORKDIR /app\nCOPY . .\nCMD ["node", "index.js"]',
};
$("template").onchange = event => { if (event.target.value) $("dockerfileForm").elements.content.value = templates[event.target.value]; };
$("dockerfileForm").elements.content.value = templates.python;
$("dockerfileForm").onsubmit = event => {
  event.preventDefault();
  const data = formData(event.target);
  act(event.submitter, "Saving the Dockerfile", async () => {
    let answer = await api("dockerfiles/save", data);
    if (answer.question === "file_exists") {
      if (!await ask("Replace the Dockerfile?", `${answer.name} already exists. Its current text will be lost.`, [["yes", "Replace", "danger"]])) return null;
      answer = await api("dockerfiles/save", { ...data, overwrite: true });
    }
    $("buildForm").elements.path.value = answer.path;
    return answer;
  });
};
$("buildForm").onsubmit = event => {
  event.preventDefault();
  const data = formData(event.target), text = `Building ${data.name}:${data.tag}`;
  act(event.submitter, text, async () => follow(await api("images/build", data), text));
};
$("searchForm").onsubmit = event => {
  event.preventDefault();
  act(event.submitter, "Searching Docker Hub", async () => {
    const { results } = await api("hub/search", formData(event.target));
    $("hubSheet").hidden = false;
    $("hubList").replaceChildren(table(["Image", "Description", "Stars", ""], results.map(item => [
      el("div", {}, item.name, item.official ? el("div", { style: "color:var(--good)" }, "Official") : null), item.description, num(item.stars.toLocaleString("en")),
      actions(button("Download", click => pull(click.target, item.name)))]), "Nothing found. Try a shorter word."));
    return null;
  });
};
$("pullForm").onsubmit = event => { event.preventDefault(); pull(event.submitter, formData(event.target).image.trim()); };
$("imageFilter").oninput = drawImages;

/* ---------- navigation and refresh ---------- */
const load = () => loaders[page]();
const PARENTS = { vm: "vms", container: "containers" };
function open(address) {
  const [name, ...rest] = address.split("/");
  page = loaders[name] ? name : "overview";
  item = decodeURIComponent(rest.join("/"));
  visit++;
  folder = "";
  $("screen").replaceChildren(); $("consoleText").textContent = $("consoleFolder").textContent = $("logs").textContent = "";
  for (const section of document.querySelectorAll("main > section")) section.hidden = section.id !== page;
  for (const link of $("nav").children) link.dataset.page === (PARENTS[page] || page) ? link.setAttribute("aria-current", "page") : link.removeAttribute("aria-current");
  return load().catch(error => show("bad", error.message));
}
/* Change the page without clearing the message at the top */
function goTo(address) { history.pushState(null, "", "#" + address); open(address); }
$("nav").onclick = event => { if (event.target.dataset.page) location.hash = event.target.dataset.page; };
window.onpopstate = () => { $("result").querySelector(".wait") || $("result").replaceChildren(); open(location.hash.slice(1)); };

async function checkTools() {
  const words = { ready: "is ready", stopped: "is not running", missing: "is not installed" };
  const status = await api("status");
  for (const [tool, name] of [["docker", "Docker"], ["qemu", "QEMU"]]) {
    $(tool + "Dot").className = "dot " + status[tool];
    $(tool + "Text").textContent = `${name} ${words[status[tool]]}`;
  }
}
$("refresh").onclick = async event => {
  event.target.disabled = true;
  try { await Promise.all([checkTools(), load()]); } catch (error) { show("bad", error.message); }
  event.target.disabled = false;
};
/* Live pages update by themselves while they are visible */
(async function tick() {
  for (;;) {
    await new Promise(done => setTimeout(done, 2500));
    if (["overview", "container"].includes(page) && !document.hidden && !$("dialog").open) await load().catch(() => {});
  }
})();
checkTools().catch(error => show("bad", error.message));
open(location.hash.slice(1));
