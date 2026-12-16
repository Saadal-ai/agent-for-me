// Мини-приложение «Мой юрист». Ничего не хранит на сервере: вопросы и расчёты уходят в бота через
// Telegram.WebApp.sendData (бот на компьютере владельца), история только в этом телефоне (localStorage).
(function () {
  "use strict";
  const tg = window.Telegram && window.Telegram.WebApp;
  const inTelegram = !!(tg && tg.initData);
  const $ = (s) => document.querySelector(s);
  const view = $("#view");
  const TOPICS = window.TOPICS, CALCS = window.CALCS;
  const HKEY = "myLawyerHistory";
  let stack = [];

  if (tg) { tg.ready(); tg.expand(); }
  if (!inTelegram) $("#preview").hidden = false;

  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const norm = (s) => s.toLowerCase().replace(/ё/g, "е");
  const money = (s) => String(s).replace(/\D/g, "").replace(/\B(?=(\d{3})+(?!\d))/g, " ");
  const today = () => new Date().toISOString().slice(0, 10);

  function history() { try { return JSON.parse(localStorage.getItem(HKEY) || "[]"); } catch (e) { return []; } }
  function remember(item) {
    const h = history(); h.unshift(Object.assign({at: new Date().toISOString()}, item));
    localStorage.setItem(HKEY, JSON.stringify(h.slice(0, 50)));
  }

  function send(payload, item) {
    const data = JSON.stringify(Object.assign({v: 1}, payload));
    if (!inTelegram) { toast("Просмотр вне Telegram: отправлено бы " + data.length + " байт."); return; }
    remember(item);
    tg.HapticFeedback && tg.HapticFeedback.notificationOccurred("success");
    tg.sendData(data); // приложение закроется, ответ придёт в чат с ботом
  }

  function toast(msg) {
    if (tg && tg.showAlert && inTelegram) tg.showAlert(msg); else { const d = document.createElement("div");
      d.className = "small"; d.textContent = msg; view.prepend(d); setTimeout(() => d.remove(), 4000); }
  }

  // --- навигация ---
  function go(screen, arg, root) {
    if (root) stack = [];
    stack.push([screen, arg]);
    render();
  }
  function back() { if (stack.length > 1) { stack.pop(); render(); } }
  $("#back").onclick = back;
  if (tg && tg.BackButton) tg.BackButton.onClick(back);
  document.querySelectorAll("#tabs button").forEach((b) => b.onclick = () => go(b.dataset.tab, null, true));

  function render() {
    const [screen, arg] = stack[stack.length - 1];
    const canBack = stack.length > 1;
    $("#back").hidden = !canBack;
    if (tg && tg.BackButton) canBack ? tg.BackButton.show() : tg.BackButton.hide();
    const root = stack[0][0];
    document.querySelectorAll("#tabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === root));
    window.scrollTo(0, 0);
    SCREENS[screen](arg);
  }
  const setTitle = (t) => { $("#title").textContent = t; };

  // --- экраны ---
  const SCREENS = {
    home() {
      setTitle("Мой юрист");
      view.innerHTML = `<input id="q" class="search" type="search" placeholder="🔎 Поиск: «штраф», «пеня», «возврат»…">
        <div id="found"></div><div class="grid" id="grid"></div>
        <div class="sec">Недавние</div><div id="recent"></div>`;
      $("#grid").innerHTML = TOPICS.map((t) => `<button class="card" data-topic="${t.id}"><div class="ic">${t.icon}</div>
        <div class="ct">${esc(t.title)}</div><div class="cs">${esc(t.sub)}</div></button>`).join("");
      view.querySelectorAll("[data-topic]").forEach((b) => b.onclick = () => go("topic", b.dataset.topic));
      const h = history().slice(0, 3);
      $("#recent").innerHTML = h.length ? h.map(histRow).join("") : `<div class="small">Пока пусто.</div>`;
      $("#q").oninput = (e) => search(e.target.value);
    },
    topic(id) {
      const t = TOPICS.find((x) => x.id === id);
      setTitle(t.icon + " " + t.title);
      const calcs = (t.calcs || []).map((c) => `<button class="li" data-calc="${c}"><span>${CALCS[c].icon} ${esc(CALCS[c].title)}</span><span class="arrow">›</span></button>`).join("");
      view.innerHTML = `<div class="box"><b>${esc(t.title)}</b><p class="cs">${esc(t.sub)}</p></div>
        <div class="sec">Частые вопросы</div>
        ${t.ask.map((q, i) => `<button class="li" data-q="${i}"><span>${esc(q)}</span><span class="arrow">›</span></button>`).join("")}
        ${calcs ? `<div class="sec">Посчитать</div>${calcs}` : ""}
        <button class="btn" id="own">Задать свой вопрос</button>`;
      view.querySelectorAll("[data-q]").forEach((b) => b.onclick = () => go("ask", {topic: t.id, text: t.ask[+b.dataset.q]}));
      view.querySelectorAll("[data-calc]").forEach((b) => b.onclick = () => go("calc", b.dataset.calc));
      $("#own").onclick = () => go("ask", {topic: t.id, text: ""});
    },
    ask(arg) {
      arg = arg || {};
      const topic = TOPICS.find((x) => x.id === arg.topic);
      let agent = topic ? topic.agent : "auto";
      setTitle("Спросить");
      view.innerHTML = `<div class="box"><label for="text">Ваш вопрос${topic ? " · " + esc(topic.title) : ""}</label>
        <textarea id="text" maxlength="2000" placeholder="Опишите ситуацию своими словами. Имена, телефоны и номера документов не нужны.">${esc(arg.text || "")}</textarea>
        <label>Кому</label><div class="chips" id="agents">
          <button class="chip" data-a="auto">Сам выберу</button><button class="chip" data-a="legal">⚖️ Юрист</button>
          <button class="chip" data-a="finance">🧾 Налоги</button></div>
        <button class="btn" id="send">Отправить в чат</button>
        <p class="small">Ответ придёт в чат с ботом, когда компьютер включён. Каждое утверждение со ссылкой на норму,
        <span class="tag warn">не проверено юристом</span></p><div class="err" id="err"></div></div>`;
      const paint = () => view.querySelectorAll("[data-a]").forEach((b) => b.classList.toggle("on", b.dataset.a === agent));
      view.querySelectorAll("[data-a]").forEach((b) => b.onclick = () => { agent = b.dataset.a; paint(); });
      paint();
      $("#send").onclick = () => {
        const text = $("#text").value.trim();
        if (text.length < 5) { $("#err").textContent = "Напишите вопрос чуть подробнее."; return; }
        send({type: "ask", text, agent, topic: topic ? topic.id : null}, {kind: "ask", text});
      };
    },
    calcs() {
      setTitle("Расчёты");
      view.innerHTML = `<p class="small" style="margin:0 2px 8px">Считает код по ставкам из Налогового кодекса; результат придёт в чат.</p>` +
        Object.entries(CALCS).map(([id, c]) => `<button class="li" data-calc="${id}"><span>${c.icon} ${esc(c.title)}</span><span class="arrow">›</span></button>`).join("");
      view.querySelectorAll("[data-calc]").forEach((b) => b.onclick = () => go("calc", b.dataset.calc));
    },
    calc(id) {
      const c = CALCS[id];
      setTitle(c.icon + " " + c.title);
      view.innerHTML = `<div class="box">${c.fields.map(field).join("")}
        <button class="btn" id="send">Посчитать</button><div class="err" id="err"></div>
        <p class="small">Расчёт делает бот на компьютере тем же кодом, что и финансовый агент. <span class="tag warn">не проверено специалистом</span></p></div>`;
      view.querySelectorAll("input[data-money]").forEach((i) => i.oninput = () => { i.value = money(i.value); });
      $("#send").onclick = () => {
        const fields = {};
        for (const f of c.fields) {
          const el = $("#f_" + f.id);
          if (f.type === "check") { fields[f.id] = el.checked; continue; }
          const v = f.type === "money" ? el.value.replace(/\s/g, "") : el.value.trim();
          if (!v) { $("#err").textContent = "Заполните: " + f.label; return; }
          fields[f.id] = f.type === "money" || (f.type === "number" && /^\d+$/.test(v)) ? Number(v) : v;
        }
        send({type: "calc", calc: id, fields}, {kind: "calc", text: c.title});
      };
    },
    history() {
      setTitle("История");
      const h = history();
      view.innerHTML = h.length ? h.map(histRow).join("") + `<button class="btn" id="clear" style="background:var(--hint)">Очистить историю</button>`
        : `<div class="empty">Здесь будут ваши вопросы и расчёты из приложения.<br>Ответы приходят в чат с ботом.</div>`;
      const cl = $("#clear");
      if (cl) cl.onclick = () => { localStorage.removeItem(HKEY); render(); };
      view.querySelectorAll("[data-again]").forEach((b) => b.onclick = () => go("ask", {text: h[+b.dataset.again].text}));
    },
  };

  function field(f) {
    const id = "f_" + f.id;
    if (f.type === "select") return `<label for="${id}">${esc(f.label)}</label><select id="${id}">${f.options.map(([v, t]) => `<option value="${v}">${esc(t)}</option>`).join("")}</select>`;
    if (f.type === "check") return `<label class="check"><input type="checkbox" id="${id}"> ${esc(f.label)}</label>`;
    if (f.type === "date") return `<label for="${id}">${esc(f.label)}</label><input id="${id}" type="date" value="${f.today ? today() : ""}">`;
    if (f.type === "money") return `<label for="${id}">${esc(f.label)}</label><input id="${id}" data-money inputmode="numeric" placeholder="2 500 000">`;
    return `<label for="${id}">${esc(f.label)}</label><input id="${id}" inputmode="decimal" value="${f.value != null ? f.value : ""}">`;
  }

  function histRow(x, i) {
    const d = new Date(x.at).toLocaleDateString("ru-RU", {day: "2-digit", month: "2-digit"});
    const again = x.kind === "ask" ? ` data-again="${i}"` : "";
    return `<button class="li"${again}><span>${x.kind === "calc" ? "🧮" : "💬"} ${esc(x.text.slice(0, 70))}</span><span class="tag ok">${d}</span></button>`;
  }

  function search(q) {
    const words = norm(q).split(/\s+/).filter((w) => w.length > 1);
    const box = $("#found");
    if (!words.length) { box.innerHTML = ""; $("#grid").hidden = false; return; }
    const hits = [];
    for (const t of TOPICS) {
      const hay = norm([t.title, t.sub, t.keys].join(" "));
      if (words.some((w) => hay.includes(w))) hits.push(`<button class="li" data-topic="${t.id}"><span>${t.icon} ${esc(t.title)}</span><span class="arrow">›</span></button>`);
      t.ask.forEach((a, i) => { if (words.every((w) => norm(a).includes(w))) hits.push(`<button class="li" data-ask="${t.id}:${i}"><span>💬 ${esc(a)}</span><span class="arrow">›</span></button>`); });
    }
    for (const [id, c] of Object.entries(CALCS)) if (words.some((w) => norm(c.title).includes(w))) hits.push(`<button class="li" data-calc="${id}"><span>${c.icon} ${esc(c.title)}</span><span class="arrow">›</span></button>`);
    $("#grid").hidden = true;
    box.innerHTML = (hits.length ? hits.join("") : `<div class="small">Ничего не нашлось.</div>`) +
      `<button class="btn" id="askq">Спросить: «${esc(q.trim().slice(0, 40))}»</button>`;
    box.querySelectorAll("[data-topic]").forEach((b) => b.onclick = () => go("topic", b.dataset.topic));
    box.querySelectorAll("[data-calc]").forEach((b) => b.onclick = () => go("calc", b.dataset.calc));
    box.querySelectorAll("[data-ask]").forEach((b) => b.onclick = () => { const [t, i] = b.dataset.ask.split(":");
      go("ask", {topic: t, text: TOPICS.find((x) => x.id === t).ask[+i]}); });
    $("#askq").onclick = () => go("ask", {text: q.trim()});
  }

  go("home", null, true);
})();
