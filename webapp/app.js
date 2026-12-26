// Мини-приложение «Мой юрист». Ничего не хранит на сервере: вопросы и расчёты уходят в бота через
// Telegram.WebApp.sendData (бот на компьютере владельца); история, избранное и черновик только в этом телефоне.
(function () {
  "use strict";
  const tg = window.Telegram && window.Telegram.WebApp;
  // Кнопка клавиатуры открывает страницу без initData (Telegram не передаёт данные пользователя), поэтому
  // признак «мы в Telegram» это платформа: вне Telegram она "unknown".
  const inTelegram = !!(tg && (tg.initData || (tg.platform && tg.platform !== "unknown")));
  const $ = (s) => document.querySelector(s);
  const view = $("#view");
  const TOPICS = window.TOPICS, CALCS = window.CALCS;
  const K = {hist: "myLawyerHistory", fav: "myLawyerFav", draft: "myLawyerDraft", lang: "myLawyerLang", chat: "myLawyerChat"};
  const STEPS = window.STEPS || {};

  const STR = {
    ru: {app: "Мой юрист", preview: "Режим просмотра: страница открыта не из Telegram, отправка в бота выключена.",
      tab_home: "Главная", tab_ask: "Спросить", tab_calcs: "Расчёты", tab_history: "История",
      search: "🔎 Поиск: «штраф», «пеня», «возврат»…", fav: "Избранное", topics: "Все темы", recent: "Недавние", empty: "Пока пусто.",
      faq: "Частые вопросы", count: "Посчитать", own: "Задать свой вопрос", ask: "Спросить", your_q: "Ваш вопрос",
      q_ph: "Опишите ситуацию своими словами. Имена, телефоны и номера документов не нужны.", to: "Кому",
      auto: "Сам выберу", legal: "⚖️ Юрист", finance: "🧾 Налоги", send: "Отправить в чат",
      ask_note: "Ответ придёт в чат с ботом, когда компьютер включён. Каждое утверждение со ссылкой на норму.",
      unverified: "не проверено юристом", short: "Напишите вопрос чуть подробнее.", calcs: "Расчёты",
      calcs_note: "Считает код по ставкам из Налогового кодекса; результат придёт в чат.", calc_btn: "Посчитать",
      calc_note: "Расчёт делает бот на компьютере тем же кодом, что и финансовый агент.", unverified_fin: "не проверено специалистом",
      fill: "Заполните: ", history: "История", clear: "Очистить историю",
      hist_empty: "Здесь будут ваши вопросы и расчёты из приложения. Ответы приходят в чат с ботом.",
      nothing: "Ничего не нашлось.", ask_this: "Спросить: ", draft: "Черновик сохранён",
      pd: "Похоже, в вопросе есть личные данные (телефон, паспорт или ПИНФЛ). Для ответа они не нужны: бот всё равно их вырежет.",
      preview_sent: "Просмотр вне Telegram: отправлено бы ",
      tab_chat: "Чат", chat_title: "Чат с агентом", hello: "Здравствуйте! Что случилось? Выберите тему или просто напишите вопрос своими словами.",
      own_q: "✍️ Свой вопрос", own_hint: "Напишите вопрос сообщением внизу.", skip: "Пропустить", ready: "Отправлю агенту такой вопрос:",
      ready2: "Можно дописать подробности сообщением или отправить.", send_agent: "✅ Отправить агенту", restart: "🔄 Начать заново",
      sent: "Отправлено. Ответ со ссылками на нормы придёт в чат с ботом, когда компьютер включён. Вопрос и ответ останутся там.", new_q: "Новый вопрос",
      not_sent: "Не отправлено: приложение открыто не той кнопкой. Закройте его и откройте кнопкой «📱 Приложение» внизу чата с ботом (если её нет, отправьте боту /app). Вопрос сохранён.",
      step: "Шаг", of: "из", type_ph: "Сообщение…", details: "Подробности",
      here: "📲 Ответ прямо здесь", here_dev: "🚧 В разработке: ответ прямо в приложении включится, когда Telegram даст доступ к Serverless. Пока нажмите «Отправить агенту», ответ придёт в чат с ботом.",
      cloud_sent: "Принял вопрос. Ответ появится здесь, когда компьютер с агентом включён (обычно несколько минут).",
      cloud_fail: "Не смог ответить на этот вопрос. Попробуйте переформулировать или спросите в чате с ботом.",
      cloud_err: "Не получилось отправить: ", answer_tag: "не проверено специалистом", waiting: "⏳ Жду ответ…", bytes: " байт.", fav_add: "В избранное", fav_del: "Убрать из избранного"},
    uz: {app: "Mening yuristim", preview: "Ko'rish rejimi: sahifa Telegramdan ochilmagan, botga yuborish o'chirilgan.",
      tab_home: "Bosh sahifa", tab_ask: "So'rash", tab_calcs: "Hisob-kitob", tab_history: "Tarix",
      search: "🔎 Qidiruv: «jarima», «penya», «qaytarish»…", fav: "Saralangan", topics: "Barcha mavzular", recent: "Oxirgilar", empty: "Hozircha bo'sh.",
      faq: "Ko'p beriladigan savollar", count: "Hisoblash", own: "O'z savolimni berish", ask: "So'rash", your_q: "Savolingiz",
      q_ph: "Vaziyatni o'z so'zlaringiz bilan yozing. Ism, telefon va hujjat raqamlari kerak emas.", to: "Kimga",
      auto: "O'zi tanlasin", legal: "⚖️ Yurist", finance: "🧾 Soliqlar", send: "Chatga yuborish",
      ask_note: "Javob kompyuter yoqilganda bot chatiga keladi. Har bir fikr normaga havola bilan.",
      unverified: "yurist tekshirmagan", short: "Savolni biroz batafsilroq yozing.", calcs: "Hisob-kitob",
      calcs_note: "Soliq kodeksidagi stavkalar bo'yicha kod hisoblaydi; natija chatga keladi.", calc_btn: "Hisoblash",
      calc_note: "Hisobni kompyuterdagi bot moliya agenti bilan bir xil kod bilan bajaradi.", unverified_fin: "mutaxassis tekshirmagan",
      fill: "To'ldiring: ", history: "Tarix", clear: "Tarixni tozalash",
      hist_empty: "Bu yerda ilovadan yuborgan savol va hisoblaringiz bo'ladi. Javoblar bot chatiga keladi.",
      nothing: "Hech narsa topilmadi.", ask_this: "So'rash: ", draft: "Qoralama saqlandi",
      pd: "Savolda shaxsiy ma'lumotlar (telefon, pasport yoki JShShIR) borga o'xshaydi. Javob uchun ular kerak emas: bot ularni baribir o'chiradi.",
      preview_sent: "Telegramdan tashqari ko'rish: yuborilgan bo'lardi ",
      tab_chat: "Suhbat", chat_title: "Agent bilan suhbat", hello: "Assalomu alaykum! Nima bo'ldi? Mavzuni tanlang yoki savolingizni o'z so'zlaringiz bilan yozing.",
      own_q: "✍️ O'z savolim", own_hint: "Savolingizni pastda xabar qilib yozing.", skip: "O'tkazib yuborish", ready: "Agentga shunday savol yuboraman:",
      ready2: "Tafsilotlarni xabar qilib qo'shishingiz yoki yuborishingiz mumkin.", send_agent: "✅ Agentga yuborish", restart: "🔄 Qaytadan boshlash",
      sent: "Yuborildi. Normalarga havolali javob kompyuter yoqilganda bot chatiga keladi. Savol ham, javob ham o'sha yerda qoladi.", new_q: "Yangi savol",
      not_sent: "Yuborilmadi: ilova boshqa tugma bilan ochilgan. Uni yoping va bot chatining pastidagi «📱 Приложение» tugmasi bilan oching (tugma bo'lmasa, botga /app yuboring). Savol saqlandi.",
      step: "Qadam", of: "/", type_ph: "Xabar…", details: "Tafsilotlar",
      here: "📲 Javob shu yerda", here_dev: "🚧 Ishlab chiqilmoqda: ilova ichidagi javob Telegram Serverlessga ruxsat bergach yoqiladi. Hozircha «Agentga yuborish»ni bosing, javob bot chatiga keladi.",
      cloud_sent: "Savol qabul qilindi. Javob agentli kompyuter yoqilganda shu yerda paydo bo'ladi (odatda bir necha daqiqa).",
      cloud_fail: "Bu savolga javob bera olmadim. Boshqacha yozib ko'ring yoki bot chatida so'rang.",
      cloud_err: "Yuborib bo'lmadi: ", answer_tag: "mutaxassis tekshirmagan", waiting: "⏳ Javob kutilmoqda…", bytes: " bayt.", fav_add: "Saralanganga", fav_del: "Saralangandan olish"},
  };

  function load(key, def) { try { const v = JSON.parse(localStorage.getItem(key)); return v == null ? def : v; } catch (e) { return def; } }
  function save(key, v) { localStorage.setItem(key, JSON.stringify(v)); }

  const userLang = inTelegram && tg.initDataUnsafe && tg.initDataUnsafe.user && tg.initDataUnsafe.user.language_code;
  let lang = load(K.lang, userLang === "uz" ? "uz" : "ru");
  const t = (k) => STR[lang][k] || STR.ru[k];
  const L = (o, k) => (lang === "uz" && o[k + "_uz"]) || o[k];

  if (tg) { tg.ready(); tg.expand(); }
  // Ответ прямо в приложении: только когда страница лежит на Telegram Serverless (app<id>.tgcloud.ai),
  // там работают облачные функции ask/answers (папка serverless/). Иначе кнопка показывает «В разработке».
  const cloud = inTelegram && tg.initData && tg.Serverless && typeof tg.Serverless.call === "function" && /\.tgcloud\.ai$/.test(location.hostname);
  function call(name, input) {
    return new Promise((resolve, reject) => {
      try { tg.Serverless.call(name, input, (err, res) => err ? reject(err) : resolve(res)); }
      catch (e) { reject({message: e && e.message || "call failed"}); }
    });
  }

  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const norm = (s) => s.toLowerCase().replace(/ё/g, "е").replace(/[ʻʼ‘’`]/g, "'");
  const money = (s) => String(s).replace(/\D/g, "").replace(/\B(?=(\d{3})+(?!\d))/g, " ");
  const today = () => new Date().toISOString().slice(0, 10);
  // признаки личных данных: телефон, паспорт (AA1234567), ПИНФЛ (14 цифр)
  const PD = [/(\+?998[\s-]?)?\(?\d{2}\)?[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}\b/, /\b[A-ZА-Я]{2}\s?\d{7}\b/i, /\b\d{14}\b/];
  const hasPD = (s) => PD.some((r) => r.test(s));

  const history = () => load(K.hist, []);
  function remember(item) { save(K.hist, [Object.assign({at: new Date().toISOString()}, item)].concat(history()).slice(0, 50)); }
  const favs = () => load(K.fav, []);
  function toggleFav(id) { const f = favs(); save(K.fav, f.includes(id) ? f.filter((x) => x !== id) : f.concat(id)); }

  // --- главная кнопка: родная кнопка Telegram внизу или обычная кнопка в браузере ---
  let mainHandler = null;
  function mainButton(text, fn) {
    if (inTelegram && tg.MainButton) {
      if (mainHandler) tg.MainButton.offClick(mainHandler);
      mainHandler = fn;
      if (!fn) { tg.MainButton.hide(); return ""; }
      tg.MainButton.setText(text); tg.MainButton.onClick(fn); tg.MainButton.show();
      return "";
    }
    return fn ? `<button class="btn" id="main">${esc(text)}</button>` : "";
  }
  function bindMain(fn) { const b = $("#main"); if (b) b.onclick = fn; }

  function send(payload, item, failed) {
    const data = JSON.stringify(Object.assign({v: 1, lang}, payload));
    if (!inTelegram) { toast(t("preview_sent") + data.length + t("bytes")); if (failed) failed(); return; }
    remember(item);
    tg.HapticFeedback && tg.HapticFeedback.notificationOccurred("success");
    // приложение закроется, ответ придёт в чат с ботом. Не закрылось: открыто не кнопкой «📱 Приложение»
    // (меню, ссылка), тогда Telegram молча не передаёт данные боту.
    setTimeout(() => { if (failed) failed(); toast(t("not_sent")); }, 2500);
    tg.sendData(data);
  }
  function toast(msg) {
    if (inTelegram && tg.showAlert) { try { tg.showAlert(msg); return; } catch (e) { /* старый Telegram */ } }
    const d = document.createElement("div"); d.className = "small"; d.textContent = msg; view.prepend(d); setTimeout(() => d.remove(), 4000);
  }

  // --- навигация ---
  let stack = [];
  function go(screen, arg, root) { if (root) stack = []; stack.push([screen, arg]); render(); }
  function back() { if (stack.length > 1) { stack.pop(); render(); } }
  $("#back").onclick = back;
  if (tg && tg.BackButton) tg.BackButton.onClick(back);
  document.querySelectorAll("#tabs button").forEach((b) => b.onclick = () => go(b.dataset.tab, null, true));
  $("#lang").onclick = () => { lang = lang === "ru" ? "uz" : "ru"; save(K.lang, lang); render(); };

  function render() {
    const [screen, arg] = stack[stack.length - 1];
    const canBack = stack.length > 1;
    $("#back").hidden = !canBack;
    $("#back").textContent = lang === "uz" ? "‹ Orqaga" : "‹ Назад";
    $("#lang").textContent = lang === "ru" ? "UZ" : "RU";
    document.documentElement.lang = lang;
    document.querySelectorAll("[data-t]").forEach((e) => e.textContent = t(e.dataset.t));
    $("#preview").hidden = inTelegram;
    if (tg && tg.BackButton) canBack ? tg.BackButton.show() : tg.BackButton.hide();
    const root = stack[0][0];
    document.querySelectorAll("#tabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === root));
    window.scrollTo(0, 0);
    mainButton(null, null);
    chatHook = null;
    SCREENS[screen](arg);
  }
  const setTitle = (s) => { $("#title").textContent = s; document.title = s; };
  const row = (attrs, label) => `<button class="li" ${attrs}><span>${label}</span><span class="arrow">›</span></button>`;
  const topicCard = (x) => `<button class="card" data-topic="${x.id}"><div class="ic">${x.icon}</div><div class="ct">${esc(L(x, "title"))}</div><div class="cs">${esc(L(x, "sub"))}</div></button>`;
  function bindRows(root) {
    root.querySelectorAll("[data-topic]").forEach((b) => b.onclick = () => go("topic", b.dataset.topic));
    root.querySelectorAll("[data-calc]").forEach((b) => b.onclick = () => go("calc", b.dataset.calc));
  }

  // --- экраны ---
  const SCREENS = {
    home() {
      setTitle(t("app"));
      const f = favs().map((id) => TOPICS.find((x) => x.id === id)).filter(Boolean);
      const h = history().slice(0, 3);
      view.innerHTML = `<input id="q" class="search" type="search" placeholder="${esc(t("search"))}"><div id="found"></div>
        <div id="main-list">${f.length ? `<div class="sec">⭐ ${t("fav")}</div><div class="grid" style="margin-top:0">${f.map(topicCard).join("")}</div><div class="sec">${t("topics")}</div>` : ""}
        <div class="grid"${f.length ? ' style="margin-top:0"' : ""}>${TOPICS.filter((x) => !f.includes(x)).map(topicCard).join("")}</div>
        <div class="sec">${t("recent")}</div>${h.length ? h.map(histRow).join("") : `<div class="small">${t("empty")}</div>`}</div>`;
      bindRows(view); bindHist(view, h);
      $("#q").oninput = (e) => search(e.target.value);
    },
    topic(id) {
      const x = TOPICS.find((y) => y.id === id);
      const isFav = favs().includes(id);
      setTitle(x.icon + " " + L(x, "title"));
      const asks = L(x, "ask");
      view.innerHTML = `<div class="box head"><div><b>${esc(L(x, "title"))}</b><p class="cs">${esc(L(x, "sub"))}</p></div>
          <button class="star" id="fav" title="${t(isFav ? "fav_del" : "fav_add")}">${isFav ? "⭐" : "☆"}</button></div>
        <div class="sec">${t("faq")}</div>${asks.map((q, i) => row(`data-q="${i}"`, esc(q))).join("")}
        ${(x.calcs || []).length ? `<div class="sec">${t("count")}</div>` + x.calcs.map((c) => row(`data-calc="${c}"`, CALCS[c].icon + " " + esc(L(CALCS[c], "title")))).join("") : ""}
        ${mainButton(t("own"), () => go("chat", {topic: x.id}))}`;
      bindMain(() => go("chat", {topic: x.id}));
      $("#fav").onclick = () => { toggleFav(id); tg && tg.HapticFeedback && tg.HapticFeedback.selectionChanged(); render(); };
      view.querySelectorAll("[data-q]").forEach((b) => b.onclick = () => go("chat", {topic: x.id, text: asks[+b.dataset.q]}));
      bindRows(view);
    },
    chat(arg) {
      setTitle(t("chat_title"));
      let st = load(K.chat, null);
      if (!st || (arg && (arg.topic || arg.text)) || st.sent) st = newChat(st);
      if (arg && arg.topic) {
        const x = TOPICS.find((y) => y.id === arg.topic);
        if (x) { st.msgs.push({me: true, text: x.icon + " " + L(x, "title")}); pickTopic(st, x.id, !!arg.text); }
      }
      if (arg && arg.text) { st.msgs.push({me: true, text: arg.text}); st.extra.push(arg.text); ready(st); }
      const paint = () => {
        save(K.chat, st);
        const last = st.msgs.length - 1;
        $("#chat").innerHTML = st.msgs.map((m, i) => `<div class="b ${m.me ? "out" : "in"}">${m.html ? m.text : esc(m.text).replace(/\n/g, "<br>")}</div>` +
          (i === last && m.chips ? `<div class="kb">${m.chips.map((c, j) => `<button class="k" data-chip="${j}">${esc(c.l)}</button>`).join("")}</div>` : "")).join("");
        $("#chat").querySelectorAll("[data-chip]").forEach((b) => b.onclick = () => chip(st.msgs[last].chips[+b.dataset.chip]));
        mainButton(null, null);
        if (st.ready && !st.sent && inTelegram) mainButton(t("send_agent"), submit);
        window.scrollTo(0, document.body.scrollHeight);
      };
      const chip = (c) => {
        tg && tg.HapticFeedback && tg.HapticFeedback.selectionChanged();
        if (c.a === "topic") { st.msgs.push({me: true, text: c.l}); pickTopic(st, c.v); }
        else if (c.a === "free") { st.msgs.push({me: true, text: c.l}); st.msgs.push({text: t("own_hint")}); $("#msg").focus(); }
        else if (c.a === "opt") { st.msgs.push({me: true, text: c.l}); st.answers.push([c.q, c.l]); st.step++; nextStep(st); }
        else if (c.a === "skip") { st.msgs.push({me: true, text: c.l}); st.step++; nextStep(st); }
        else if (c.a === "send") { submit(); return; }
        else if (c.a === "here") {
          if (!cloud) { st.msgs.push({text: t("here_dev"), chips: st.msgs[st.msgs.length - 1].chips}); }
          else { submitCloud(); return; }
        }
        else if (c.a === "restart") st = newChat(st);
        paint();
      };
      const submit = () => {
        const text = compose(st);
        if (text.length < 5) { st.msgs.push({text: t("short")}); paint(); return; }
        const before = st.msgs.slice();
        st.msgs.push({text: t("sent"), chips: [{l: t("new_q"), a: "restart"}]});
        st.sent = true; save(K.chat, st);
        const failed = () => { st.msgs = before; st.sent = false; paint(); };
        const topic = TOPICS.find((x) => x.id === st.topic);
        send({type: "ask", text, agent: topic ? topic.agent : "auto", topic: st.topic}, {kind: "ask", text}, failed);
        if (st.sent) paint();
      };
      const submitCloud = () => {
        const text = compose(st);
        if (text.length < 5) { st.msgs.push({text: t("short")}); paint(); return; }
        const topic = TOPICS.find((x) => x.id === st.topic);
        st.msgs.forEach((m) => { delete m.chips; });
        st.msgs.push({text: t("waiting")}); paint();
        call("ask", {text, agent: topic ? topic.agent : "auto", topic: st.topic, lang}).then((res) => {
          st.msgs.pop();
          st.msgs.push({text: t("cloud_sent"), wait: res.id});
          st.sent = true; st.waiting = (st.waiting || []).concat(res.id);
          remember({kind: "ask", text}); paint(); poll();
        }).catch((e) => { st.msgs.pop(); st.msgs.push({text: t("cloud_err") + (e.message || e.type || "?"), chips: [{l: t("here"), a: "here"}, {l: t("restart"), a: "restart"}]}); paint(); });
      };
      chatHook = (fresh) => { st = fresh; paint(); };
      view.innerHTML = `<div id="chat" class="chat"></div><div class="bar"><div id="pd"></div><div class="row">
        <textarea id="msg" rows="1" maxlength="1500" placeholder="${esc(t("type_ph"))}">${esc(load(K.draft, ""))}</textarea>
        <button id="go" class="go" aria-label="send">➤</button></div></div>`;
      const ta = $("#msg");
      const check = () => { $("#pd").innerHTML = hasPD(ta.value) ? `<div class="pd">⚠ ${esc(t("pd"))}</div>` : ""; };
      ta.oninput = () => { save(K.draft, ta.value); ta.style.height = "auto"; ta.style.height = Math.min(ta.scrollHeight, 120) + "px"; check(); };
      $("#go").onclick = () => {
        const v = ta.value.trim();
        if (!v) return;
        if (st.sent) st = newChat(st);
        st.msgs.push({me: true, text: v}); st.extra.push(v);
        ta.value = ""; ta.style.height = ""; localStorage.removeItem(K.draft); check();
        ready(st); paint();
      };
      check(); paint(); poll();
    },
    calcs() {
      setTitle(t("calcs"));
      view.innerHTML = `<p class="small" style="margin:0 2px 8px">${t("calcs_note")}</p>` +
        Object.entries(CALCS).map(([id, c]) => row(`data-calc="${id}"`, c.icon + " " + esc(L(c, "title")))).join("");
      bindRows(view);
    },
    calc(id) {
      const c = CALCS[id];
      setTitle(c.icon + " " + L(c, "title"));
      const submit = () => {
        const fields = {};
        for (const f of c.fields) {
          const el = $("#f_" + f.id);
          if (f.type === "check") { fields[f.id] = el.checked; continue; }
          const v = f.type === "money" ? el.value.replace(/\s/g, "") : el.value.trim();
          if (!v) { $("#err").textContent = t("fill") + L(f, "label"); el.focus(); return; }
          fields[f.id] = f.type === "money" || (f.type === "number" && /^\d+$/.test(v)) ? Number(v) : v;
        }
        send({type: "calc", calc: id, fields}, {kind: "calc", text: L(c, "title")});
      };
      view.innerHTML = `<div class="box">${c.fields.map(field).join("")}${mainButton(t("calc_btn"), submit)}<div class="err" id="err"></div>
        <p class="small">${t("calc_note")} <span class="tag warn">${t("unverified_fin")}</span></p></div>`;
      bindMain(submit);
      view.querySelectorAll("input[data-money]").forEach((i) => i.oninput = () => { i.value = money(i.value); });
    },
    history() {
      setTitle(t("history"));
      const h = history();
      view.innerHTML = h.length ? h.map(histRow).join("") + `<button class="btn" id="clear" style="background:var(--hint)">${t("clear")}</button>`
        : `<div class="empty">${t("hist_empty")}</div>`;
      const cl = $("#clear");
      if (cl) cl.onclick = () => { localStorage.removeItem(K.hist); localStorage.removeItem(K.chat); render(); };
      bindHist(view, h);
    },
  };

  // --- чат: бот уточняет ситуацию кнопками и собирает точный вопрос для агента ---
  // Прошлая переписка остаётся на экране: old.keep это сколько сообщений относится к уже отправленным вопросам,
  // неотправленный черновик отбрасывается. Стереть всё: «Очистить историю».
  function newChat(old) {
    const past = (old ? (old.sent ? old.msgs : old.msgs.slice(0, old.keep || 0)) : []).slice(-100)
      .map((m) => { const c = Object.assign({}, m); delete c.chips; delete c.summary; return c; });
    return {keep: past.length, waiting: (old && old.waiting) || [], msgs: past.concat([{text: t("hello"), chips: TOPICS.map((x) => ({l: x.icon + " " + L(x, "title"), a: "topic", v: x.id}))
      .concat([{l: t("own_q"), a: "free"}])}]), topic: null, step: 0, answers: [], extra: [], ready: false, sent: false};
  }
  function pickTopic(st, id, quiet) {
    st.topic = id; st.step = 0; st.answers = [];
    if (!quiet) nextStep(st);
  }
  function nextStep(st) {
    const steps = STEPS[st.topic] || [];
    if (st.step >= steps.length) { ready(st); return; }
    const s = steps[st.step], q = L(s, "q");
    const head = steps.length > 1 ? `<span class="cs">${t("step")} ${st.step + 1} ${t("of")} ${steps.length}</span><div class="dots">${steps.map((_, i) => `<i class="${i <= st.step ? "on" : ""}"></i>`).join("")}</div>` : "";
    st.msgs.push({html: true, text: head + esc(q), chips: s.o.map((o) => ({l: lang === "uz" ? o[1] : o[0], a: "opt", q}))
      .concat([{l: t("skip"), a: "skip"}])});
  }
  function compose(st) {
    const topic = TOPICS.find((x) => x.id === st.topic);
    const parts = [];
    if (topic) parts.push(L(topic, "title") + ".");
    st.answers.forEach(([q, a]) => parts.push(q.replace(/\?$/, "") + ": " + a + "."));
    if (st.extra.length) parts.push((st.answers.length ? t("details") + ": " : "") + st.extra.join(" "));
    return parts.join(" ").slice(0, 2000);
  }
  function ready(st) {
    st.ready = true;
    st.msgs = st.msgs.filter((m) => !m.summary); // одна сводка вопроса: старую убираем
    st.msgs.push({summary: true, html: true, text: `${esc(t("ready"))}<div class="quote">${esc(compose(st))}</div>${esc(t("ready2"))}`,
      chips: (cloud ? [{l: t("here"), a: "here"}] : [{l: t("send_agent"), a: "send"}, {l: t("here"), a: "here"}]).concat([{l: t("restart"), a: "restart"}])});
  }

  // Опрос облака, пока есть вопросы без ответа: ответ добавляется в чат пузырём.
  let chatHook = null, polling = null;
  function poll() {
    const st = load(K.chat, null);
    if (!cloud || !st || !(st.waiting || []).length || polling) return;
    polling = setTimeout(() => {
      call("answers", {}).then((res) => {
        polling = null;
        const cur = load(K.chat, null);
        if (!cur) return;
        let changed = false;
        for (const it of res.items || []) {
          if (!(cur.waiting || []).includes(it.id) || (it.status !== "answered" && it.status !== "failed")) continue;
          cur.waiting = cur.waiting.filter((x) => x !== it.id);
          const reply = it.status === "answered"
            ? {html: true, text: esc(it.answer).replace(/\n/g, "<br>") + `<div><span class="tag warn">${esc(t("answer_tag"))}</span></div>`}
            : {text: t("cloud_fail")};
          cur.msgs = cur.msgs.map((m) => m.wait === it.id ? reply : m); // на своё место, под вопросом
          changed = true;
        }
        if (changed) {
          if (!cur.waiting.length && cur.sent) cur.msgs[cur.msgs.length - 1].chips = [{l: t("new_q"), a: "restart"}];
          save(K.chat, cur);
          tg.HapticFeedback && tg.HapticFeedback.notificationOccurred("success");
          if (chatHook && stack.length && stack[stack.length - 1][0] === "chat") chatHook(cur);
        }
        poll();
      }).catch(() => { polling = null; setTimeout(poll, 20000); });
    }, 8000);
  }

  function field(f) {
    const id = "f_" + f.id, lab = `<label for="${id}">${esc(L(f, "label"))}</label>`;
    if (f.type === "select") return lab + `<select id="${id}">${f.options.map((o) => `<option value="${o[0]}">${esc(lang === "uz" ? o[2] : o[1])}</option>`).join("")}</select>`;
    if (f.type === "check") return `<label class="check"><input type="checkbox" id="${id}"> ${esc(L(f, "label"))}</label>`;
    if (f.type === "date") return lab + `<input id="${id}" type="date" value="${f.today ? today() : ""}">`;
    if (f.type === "money") return lab + `<input id="${id}" data-money inputmode="numeric" placeholder="2 500 000">`;
    return lab + `<input id="${id}" inputmode="decimal" value="${f.value != null ? f.value : ""}">`;
  }
  function histRow(x, i) {
    const d = new Date(x.at).toLocaleDateString(lang === "uz" ? "uz-UZ" : "ru-RU", {day: "2-digit", month: "2-digit"});
    return `<button class="li" data-again="${i}"><span>${x.kind === "calc" ? "🧮" : "💬"} ${esc(x.text.slice(0, 70))}</span><span class="tag ok">${d}</span></button>`;
  }
  function bindHist(root, h) {
    root.querySelectorAll("[data-again]").forEach((b) => b.onclick = () => {
      const x = h[+b.dataset.again];
      if (x.kind === "ask") go("chat", {text: x.text});
      else { const id = Object.keys(CALCS).find((k) => CALCS[k].title === x.text || CALCS[k].title_uz === x.text); if (id) go("calc", id); }
    });
  }

  function search(q) {
    const words = norm(q).split(/\s+/).filter((w) => w.length > 1);
    const box = $("#found"), list = $("#main-list");
    if (!words.length) { box.innerHTML = ""; list.hidden = false; return; }
    const hits = [];
    for (const x of TOPICS) {
      const hay = norm([x.title, x.title_uz, x.sub, x.sub_uz, x.keys].join(" "));
      if (words.some((w) => hay.includes(w))) hits.push(row(`data-topic="${x.id}"`, x.icon + " " + esc(L(x, "title"))));
      [["ask", x.ask], ["ask_uz", x.ask_uz || []]].forEach(([k, arr]) => arr.forEach((a, i) => {
        if (words.every((w) => norm(a).includes(w))) hits.push(row(`data-ask="${x.id}:${k}:${i}"`, "💬 " + esc(a)));
      }));
    }
    for (const [id, c] of Object.entries(CALCS)) if (words.some((w) => norm(c.title + " " + c.title_uz).includes(w))) hits.push(row(`data-calc="${id}"`, c.icon + " " + esc(L(c, "title"))));
    list.hidden = true;
    box.innerHTML = (hits.length ? hits.join("") : `<div class="small">${t("nothing")}</div>`) +
      `<button class="btn" id="askq">${esc(t("ask_this"))}«${esc(q.trim().slice(0, 40))}»</button>`;
    bindRows(box);
    box.querySelectorAll("[data-ask]").forEach((b) => b.onclick = () => { const [id, k, i] = b.dataset.ask.split(":");
      go("chat", {topic: id, text: TOPICS.find((x) => x.id === id)[k][+i]}); });
    $("#askq").onclick = () => go("chat", {text: q.trim()});
  }

  go("home", null, true);
})();
