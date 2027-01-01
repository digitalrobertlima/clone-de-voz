// Clone de voz: a página. Sem bibliotecas e sem nada de fora: tudo vem deste computador.
const $ = (s) => document.querySelector(s);
const tela = $("#tela");
let E = null; // último estado que o servidor contou
let vista = {}; // guarda da tela aberta: assinatura, limpeza

// ---------- ajudas ----------
function h(tag, props = {}, ...filhos) {
  const [nome, ...classes] = tag.split(".");
  const el = document.createElement(nome);
  if (classes.length) el.className = classes.join(" ");
  for (const [k, v] of Object.entries(props)) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k in el && k !== "list" && typeof v !== "string") el[k] = v;
    else if (k === "value") el.value = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  el.append(...filhos.flat(Infinity).filter((f) => f != null && f !== false));
  return el;
}
// Como o replaceChildren, mas aceita listas e pula o que não existe.
const encher = (el, ...f) => el.replaceChildren(...f.flat(Infinity).filter((x) => x != null && x !== false));
const pintar = (...f) => encher(tela, ...f);
const ICONES = { toca: "M4 2l10 6-10 6z", mais: "M7 2h2v5h5v2H9v5H7V9H2V7h5z", baixa: "M7 1h2v7l3-3 1 1-5 5-5-5 1-1 3 3zM2 13h12v2H2z" };
function icone(n) {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  s.setAttribute("viewBox", "0 0 16 16"); s.setAttribute("aria-hidden", "true");
  const p = document.createElementNS("http://www.w3.org/2000/svg", "path");
  p.setAttribute("d", ICONES[n]); s.append(p);
  return s;
}
const num = (n, c = 1) => Number(n).toLocaleString("pt-BR", { maximumFractionDigits: c });
const tamanho = (b) => (b >= 1e9 ? `${num(b / 1e9)} GB` : `${num(b / 1e6, 0)} MB`);
function tempo(s) {
  s = Math.max(1, Math.round(s));
  if (s < 60) return `${s} s`;
  if (s < 3600) return `${Math.floor(s / 60)} min${s % 60 && s < 600 ? ` ${s % 60} s` : ""}`;
  return `${Math.floor(s / 3600)} h ${Math.round((s % 3600) / 60)} min`;
}
let relogioAviso;
function avisar(t) {
  $("#aviso").textContent = t;
  clearTimeout(relogioAviso);
  relogioAviso = setTimeout(() => ($("#aviso").textContent = ""), 6000);
}
async function resposta(r) {
  const d = await r.json().catch(() => ({}));
  if (r.status === 401) { telaCodigo(); throw new Error("Digite o código."); }
  if (!r.ok) throw new Error(d.erro || "Algo não funcionou.");
  return d;
}
async function pedir(acao, corpo = {}) {
  try {
    return await resposta(await fetch(`/api/${acao}`, { method: "POST", headers: { "X-Clone": "1" }, body: JSON.stringify(corpo) }));
  } catch (e) {
    throw e instanceof TypeError ? new Error("O programa não respondeu. A janela preta ainda está aberta?") : e;
  }
}
// Botão que faz um pedido: trava enquanto espera e mostra o erro, se houver.
function acao(texto, fazer, props = {}, ico) {
  const { classe = "", ...resto } = props;
  const b = h(`button${classe}`, { type: "button", ...resto }, ico && icone(ico), texto);
  b.addEventListener("click", async () => {
    b.disabled = true;
    try { await fazer(b); } catch (e) { avisar(e.message); }
    b.disabled = false;
  });
  return b;
}
function tocar(url, nome) {
  const s = $("#som");
  $("#tocador").hidden = false;
  $("#tocando").textContent = nome;
  s.src = url;
  s.play().catch(() => {});
}
$("#fechar-som").onclick = () => { $("#som").pause(); $("#tocador").hidden = true; };
const guardado = (k, p) => { try { return { ...p, ...JSON.parse(localStorage.getItem(k)) }; } catch { return p; } };
const guardar = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* navegação privada */ } };
const voz = (id) => E.vozes.find((v) => v.id === id);
const modelo = (id) => E.modelos.find((m) => m.id === id);
const ESSENCIAL = ["motor", "decodificador", "clone-equilibrado", "ouvido", "piper-cadu"];
const faltam = (ids) => ids.map(modelo).filter((m) => m && !m.pronto);
const soma = (ms) => ms.reduce((n, m) => n + m.tamanho, 0);
const trabalhando = (a) => a.estado === "fila" || a.estado === "falando";

function progresso(m) {
  const p = m.andamento;
  if (!p) return null;
  if (p.erro) return h("p.erro", {}, p.erro);
  const parte = Math.min(100, (100 * p.feito) / (p.total || 1));
  const i = h("i"); i.style.width = `${parte}%`;
  return h("div.pilha.junto", {}, h("div.barra", { role: "progressbar", "aria-valuenow": Math.round(parte), "aria-label": m.nome }, i), h("span.miudo", {}, `${tamanho(p.feito)} de ${tamanho(p.total)}`));
}
function deslizar(texto, o, chave, min, max, passo, mostrar, ajuda, mudou) {
  const v = h("span.valor", {}, mostrar(o[chave]));
  return h("label", {}, h("span", {}, texto, v), h("input", { type: "range", min: String(min), max: String(max), step: String(passo), value: String(o[chave]),
    oninput: (e) => { o[chave] = +e.target.value; v.textContent = mostrar(o[chave]); }, onchange: () => mudou?.() }), ajuda && h("span.miudo", {}, ajuda));
}
function escolher(texto, o, chave, opcoes, mudou) {
  return h("label", {}, texto, h("select", { onchange: (e) => { o[chave] = e.target.value; mudou?.(); } }, opcoes.map(([v, t]) => h("option", { value: v, selected: o[chave] === v }, t))));
}
const vezes = (n) => `${num(n, 2)}×`;
const FORMATOS = [["mp3", "MP3, para mandar e publicar"], ["wav", "WAV, sem perda, para editar vídeo"], ["m4a", "M4A"], ["ogg", "OGG Opus, bem leve"]];

// ---------- criar ----------
const op = guardado("opcoes", { voz: "", qualidade: "equilibrado", modo: "auto", emocao: 0.9, ritmo: 1, tom: 0, pausa_frase: 0.35, pausa_paragrafo: 0.8, formato: "mp3", igualar: true, semente: 0 });
const opcoes = () => ({ ...op, modo: op.modo === "auto" ? "" : op.modo });

function telaCriar() {
  if (!voz(op.voz)) op.voz = (E.vozes.find((v) => v.tipo !== "pronta") || E.vozes.find((v) => v.pode) || E.vozes[0]).id;
  const texto = h("textarea.roteiro", { id: "roteiro", placeholder: "Escreva ou cole aqui o que você quer ouvir.", "aria-label": "Texto para falar", spellcheck: true });
  texto.value = guardado("texto", { t: "" }).t;
  const conta = h("p.miudo", { "aria-live": "polite" });
  const lugarBotao = h("div");
  let espera;
  const mudou = () => { guardar("opcoes", op); guardar("texto", { t: texto.value }); clearTimeout(espera); espera = setTimeout(prever, 350); };
  texto.addEventListener("input", mudou);

  const gerar = acao("Gerar voz", async () => {
    const { id } = await pedir("falar", { texto: texto.value, opcoes: opcoes() });
    await buscar();
    location.hash = `audio/${id}`;
  }, { classe: ".forte.grande" });
  async function prever() {
    if (!texto.value.trim()) { conta.textContent = "O tempo de espera aparece aqui quando houver texto."; conta.className = "miudo"; gerar.disabled = true; return lugarBotao.replaceChildren(gerar); }
    try {
      const p = await pedir("previa", { texto: texto.value, opcoes: opcoes() });
      conta.className = "miudo";
      conta.textContent = `${p.trechos.length} ${p.trechos.length === 1 ? "trecho" : "trechos"}, perto de ${tempo(p.duracao)} de áudio. Deve levar ${tempo(p.espera)}${p.medido ? "." : ", um chute até eu medir este computador."}`;
      const ms = faltam(p.falta);
      const baixando = ms.some((m) => m.andamento && !m.andamento.erro);
      gerar.disabled = false;
      lugarBotao.replaceChildren(ms.length
        ? baixando ? h("p", {}, "Baixando o que falta. ", h("a", { href: "#ajustes" }, "Ver andamento"))
          : acao(`Baixar o que falta (${tamanho(soma(ms))})`, async () => { await pedir("baixar", { itens: p.falta }); await buscar(); prever(); }, { classe: ".forte.grande" })
        : gerar);
    } catch (e) { conta.textContent = e.message; conta.className = "erro"; gerar.disabled = true; lugarBotao.replaceChildren(gerar); }
  }
  vista.aoMudar = prever;

  const por = (marca) => { texto.focus(); texto.setRangeText(marca, texto.selectionStart, texto.selectionEnd, "end"); mudou(); };
  const arquivo = h("input", { type: "file", accept: ".txt,.md,text/plain", hidden: true, onchange: async (e) => { const f = e.target.files[0]; if (f) { texto.value = await f.text(); mudou(); } e.target.value = ""; } });
  const nomes = E.vozes.filter((v) => v.pode);
  const trocar = h("select", { "aria-label": "Trocar de voz a partir do cursor", onchange: (e) => { if (e.target.value) por(`[voz: ${e.target.value}] `); e.target.value = ""; } },
    h("option", { value: "" }, "Trocar a voz aqui"), nomes.map((v) => h("option", { value: v.nome }, v.nome)));
  trocar.style.width = "auto";

  const lista = [...E.vozes].filter((v) => v.pode || v.tipo === "pronta");
  pintar(h("h1", {}, "O que você quer ouvir?"), h("div.duas", {},
    h("section.pilha", {}, texto,
      h("div.fila", {}, h("button", { type: "button", onclick: () => por(" [pausa 1] ") }, "Pausa"), trocar,
        h("button", { type: "button", onclick: () => por("[ritmo 0,9] ") }, "Mudar o ritmo aqui"),
        h("button.leve", { type: "button", onclick: () => arquivo.click() }, "Abrir um .txt"), arquivo),
      h("details", {}, h("summary", {}, "Como as marcas funcionam"), h("div.pilha.junto.miudo", {},
        h("p", {}, "[pausa 1,5] faz um silêncio de um segundo e meio."), h("p", {}, "[voz: Nome] troca a voz dali em diante. Serve para diálogos."),
        h("p", {}, "[ritmo 0,9] fala mais devagar dali em diante. Acima de 1, mais rápido."), h("p", {}, "Uma linha nova faz uma pausa maior, de parágrafo.")))),
    h("section.pilha", {},
      h("fieldset.escolha", {}, h("legend", {}, "Voz"), h("div.escolha.rolar", {}, lista.map((v) => h("label", {},
        h("input", { type: "radio", name: "voz", value: v.id, checked: op.voz === v.id, onchange: () => { op.voz = v.id; qualidade.hidden = v.tipo === "pronta"; mudou(); } }),
        h("span", {}, v.nome, h("small", {}, v.tipo === "clone" ? "Voz clonada" : v.tipo === "inventada" ? "Voz inventada" : `Pronta. ${v.sobre}`)),
        v.tipo !== "pronta" && h("button.leve", { type: "button", "aria-label": `Ouvir a gravação de ${v.nome}`, onclick: (e) => { e.preventDefault(); tocar(`/som/voz/${v.id}/timbre.wav`, v.nome); } }, icone("toca"))))),
        !E.vozes.some((v) => v.tipo !== "pronta") && h("a.botao", { href: "#clonar" }, "Clonar a minha voz")),
      vista.qualidade = h("fieldset.escolha.lado", {}, h("legend", {}, "Qualidade"), [["rapido", "Rascunho"], ["equilibrado", "Equilibrado"], ["melhor", "Caprichado"]].map(([v, t]) =>
        h("label", {}, h("input", { type: "radio", name: "qualidade", checked: op.qualidade === v, onchange: () => { op.qualidade = v; mudou(); } }), t))),
      conta, lugarBotao,
      h("details.folha", {}, h("summary", {}, "Personalizar"), h("div.pilha", {},
        deslizar("Emoção", op, "emocao", 0.3, 1.3, 0.05, (n) => num(n, 2), "Mais alta varia mais e arrisca mais.", mudou),
        deslizar("Ritmo", op, "ritmo", 0.7, 1.5, 0.05, vezes, null, mudou),
        deslizar("Tom", op, "tom", -4, 4, 0.5, (n) => (n > 0 ? `+${num(n)}` : num(n)), "Mais grave ou mais agudo, em semitons.", mudou),
        deslizar("Pausa entre frases", op, "pausa_frase", 0, 1.5, 0.05, (n) => `${num(n, 2)} s`, null, mudou),
        deslizar("Pausa entre parágrafos", op, "pausa_paragrafo", 0, 3, 0.1, (n) => `${num(n)} s`, null, mudou),
        escolher("Jeito de clonar", op, "modo", [["auto", "Automático (recomendado)"], ["timbre", "Só o timbre, narração solta"], ["texto", "Timbre e jeito de falar"]], mudou),
        escolher("Formato", op, "formato", FORMATOS, mudou),
        h("label.marcar", {}, h("input", { type: "checkbox", checked: op.igualar, onchange: (e) => { op.igualar = e.target.checked; mudou(); } }), h("span", {}, "Igualar o volume, no padrão do YouTube")),
        h("label", {}, "Número da sorte", h("input", { type: "number", min: "0", value: String(op.semente || ""), placeholder: "Sorteado", oninput: (e) => { op.semente = +e.target.value || 0; mudou(); } }), h("span.miudo", {}, "O mesmo número com o mesmo texto repete a mesma fala.")),
        h("button.leve", { type: "button", onclick: () => { Object.assign(op, { emocao: 0.9, ritmo: 1, tom: 0, pausa_frase: 0.35, pausa_paragrafo: 0.8, modo: "auto", semente: 0, igualar: true }); mudou(); telaCriar(); } }, "Voltar ao padrão"))))));
  const qualidade = vista.qualidade;
  qualidade.hidden = voz(op.voz).tipo === "pronta";
  prever();
}

// ---------- áudios ----------
const ESTADOS = { fila: "Na fila", falando: "Falando", pronto: "Pronto", parado: "Parado", erro: "Deu erro" };
function situacao(a) {
  if (a.estado === "falando") return `${a.feitos} de ${a.total} trechos${a.falta ? `, faltam uns ${tempo(a.falta)}` : ""}`;
  if (a.estado === "pronto") return `${tempo(a.duracao)}, ${a.formato.toUpperCase()}`;
  return ESTADOS[a.estado];
}
function barraDe(a) { const i = h("i"); i.style.width = `${(100 * a.feitos) / a.total}%`; return h("div.barra", {}, i); }

function telaAudios() {
  pintar(h("h1", {}, "Seus áudios"), E.audios.length
    ? h("ul.itens", {}, E.audios.map((a) => h("li", {},
        h("div", {}, h("a.titulo", { href: `#audio/${a.id}` }, a.titulo), h("p.miudo", {}, `${voz(a.voz)?.nome || "Voz apagada"}. ${situacao(a)}. ${new Date(a.criado * 1000).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })}`), a.erro && h("p.erro", {}, a.erro)),
        h("div.fila", {}, a.estado === "pronto" && h("button", { type: "button", onclick: () => ouvirFinal(a) }, icone("toca"), "Ouvir"),
          trabalhando(a) && acao("Parar", () => pedir("cancelar", { id: a.id }).then(buscar)),
          (a.estado === "parado" || a.estado === "erro") && acao("Continuar", () => pedir("continuar", { id: a.id }).then(buscar)),
          h("a.botao", { href: `#audio/${a.id}` }, "Abrir")),
        a.estado === "falando" && barraDe(a))))
    : h("div.pilha", {}, h("p", {}, "Nenhum áudio ainda. O primeiro nasce na tela Criar."), h("div", {}, h("a.botao.forte", { href: "#criar" }, "Criar um áudio"))));
}
const caminho = (id, nome) => `/som/audio/${id}/${nome}`;
async function ouvirFinal(a) {
  try { const t = await resposta(await fetch(`/api/audio/${a.id}`)); tocar(caminho(a.id, t.final), a.titulo); } catch (e) { avisar(e.message); }
}

async function telaAudio(id) {
  const minha = vista;
  let t;
  try { t = await resposta(await fetch(`/api/audio/${id}`)); } catch (e) { return pintar(h("p.aviso", {}, e.message), h("a", { href: "#audios" }, "Voltar aos áudios")); }
  if (vista !== minha) return;
  const a = E.audios.find((x) => x.id === id);
  if (!a) return;
  const mexer = (corpo) => pedir("trecho", { id, ...corpo }).then(buscar);
  const o = { ...t.opcoes };
  const ocupado = trabalhando(t);
  pintar(
    h("a", { href: "#audios" }, "Voltar aos áudios"),
    h("div.pilha.junto", {}, h("h1", {}, t.titulo), h("p.miudo", {}, `${voz(t.opcoes.voz)?.nome || "Voz apagada"}. ${situacao(a)}`)),
    t.erro && h("p.aviso", {}, t.erro), t.estado === "falando" && barraDe(a),
    h("div.fila", {},
      t.final && h("button.forte", { type: "button", onclick: () => tocar(caminho(id, t.final), t.titulo) }, icone("toca"), "Ouvir tudo"),
      t.final && !ocupado && h("a.botao", { href: `${caminho(id, t.final)}?baixar` }, icone("baixa"), `Baixar ${t.opcoes.formato.toUpperCase()}`),
      t.final && !ocupado && h("a.botao", { href: `${caminho(id, "legenda.srt")}?baixar` }, icone("baixa"), "Baixar legenda"),
      ocupado && acao("Parar", () => pedir("cancelar", { id }).then(buscar)),
      (t.estado === "parado" || t.estado === "erro") && acao("Continuar", () => pedir("continuar", { id }).then(buscar), { classe: ".forte" }),
      h("button.leve", { type: "button", onclick: () => { guardar("texto", { t: t.texto }); Object.assign(op, t.opcoes, { modo: t.opcoes.modo || "auto" }); guardar("opcoes", op); location.hash = "criar"; } }, "Usar este texto de novo"),
      acao("Apagar", async () => { if (await certeza("Apagar este áudio e todas as tentativas?")) { await pedir("apagar-audio", { id }); await buscar(); location.hash = "audios"; } }, { classe: ".leve" })),
    h("div.duas", {},
      h("section.pilha", {}, h("div.pilha.junto", {}, h("h2", {}, "Trecho por trecho"), h("p.miudo", {}, "Um trecho não ficou bom? Peça outra tentativa só dele. O resto continua como está.")),
        h("ol.trechos", {}, t.trechos.map((x) => trecho(t, x, mexer)))),
      h("section.folha.pilha", {}, h("h2", {}, "Acabamento"), h("p.miudo", {}, "Muda o áudio inteiro em segundos, sem falar de novo."),
        deslizar("Ritmo", o, "ritmo", 0.7, 1.5, 0.05, vezes), deslizar("Tom", o, "tom", -4, 4, 0.5, (n) => (n > 0 ? `+${num(n)}` : num(n))),
        deslizar("Pausa entre frases", o, "pausa_frase", 0, 1.5, 0.05, (n) => `${num(n, 2)} s`), deslizar("Pausa entre parágrafos", o, "pausa_paragrafo", 0, 3, 0.1, (n) => `${num(n)} s`),
        escolher("Formato", o, "formato", FORMATOS),
        acao("Aplicar", () => pedir("mudar-audio", { id, ritmo: o.ritmo, tom: o.tom, pausa_frase: o.pausa_frase, pausa_paragrafo: o.pausa_paragrafo, formato: o.formato }).then(buscar), { disabled: !t.final }))));
}
function trecho(t, x, mexer) {
  const k = x.tentativas.find((y) => y.arquivo === x.escolhida) || x.tentativas[0];
  const ouvir = (y) => tocar(caminho(t.id, y.arquivo), x.texto);
  const fala = h("p.fala", {}, x.texto);
  const editar = () => {
    const c = h("textarea", { rows: "3", "aria-label": "Texto do trecho" });
    c.value = x.texto;
    vista.editando = true;
    fala.replaceWith(h("div.pilha.junto", {}, c, h("div.fila", {}, acao("Falar o texto novo", async () => { vista.editando = false; await mexer({ numero: x.id, texto: c.value }); vista.assinatura = ""; mostrar(); }, { classe: ".forte" }),
      h("button.leve", { type: "button", onclick: () => { vista.editando = false; vista.assinatura = ""; mostrar(); } }, "Cancelar"))));
    c.focus();
  };
  const nota = k && k.nota < 0.82 ? h("p.erro", {}, `Confira: o ouvido entendeu “${k.ouviu || "nada"}”.`) : null;
  return h("li", {}, h("button.toque", { type: "button", disabled: !k, "aria-label": `Ouvir o trecho ${x.id + 1}`, onclick: () => ouvir(k) }, icone("toca")), fala,
    h("div.pilha.junto.baixo", {}, x.voz && h("p.miudo", {}, `Voz: ${x.voz}`), nota,
      h("div.fila", {},
        x.tentativas.length > 1 && x.tentativas.map((y, i) => h("button.tentativa", { type: "button", "aria-pressed": String(y === k), title: x.pergunta ? (y.sobe > 0.5 ? "A voz sobe no fim" : "A voz não sobe no fim") : "",
          onclick: () => { ouvir(y); if (y !== k) mexer({ numero: x.id, escolher: y.arquivo }).catch((e) => avisar(e.message)); } }, `Tentativa ${i + 1}`, x.pergunta && y.sobe > 0.5 ? " ↗" : "")),
        k && acao("Outra tentativa", () => mexer({ numero: x.id, refazer: true }), { classe: ".leve" }), k && h("button.leve", { type: "button", onclick: editar }, "Mudar o texto"),
        k && h("label.pausa", {}, "Pausa", h("input", { type: "number", min: "0", max: "30", step: "0.1", value: String(x.pausa), onchange: (e) => mexer({ numero: x.id, pausa: +e.target.value }).catch((er) => avisar(er.message)) }), "s"),
        !k && h("span.miudo", {}, t.estado === "falando" ? "Ainda não chegou aqui" : "Sem áudio"))));
}
function certeza(pergunta) {
  // Janela própria: a do navegador trava a página inteira.
  return new Promise((ok) => {
    const d = h("dialog.folha", {}, h("div.pilha", {}, h("p", {}, pergunta), h("div.fila", {}, h("button.forte", { type: "button", onclick: () => { d.close("sim"); } }, "Apagar"), h("button", { type: "button", onclick: () => d.close() }, "Cancelar"))));
    d.addEventListener("close", () => { d.remove(); ok(d.returnValue === "sim"); });
    document.body.append(d);
    d.showModal();
  });
}

// ---------- vozes ----------
function telaVozes() {
  const minhas = E.vozes.filter((v) => v.tipo !== "pronta");
  const prontas = E.vozes.filter((v) => v.tipo === "pronta");
  pintar(
    h("div.fila.entre", {}, h("h1", {}, "Vozes"), h("div.fila", {}, h("a.botao.forte", { href: "#clonar" }, icone("mais"), "Clonar uma voz"), h("a.botao", { href: "#inventar" }, "Inventar uma voz"))),
    h("section.pilha", {}, h("h2", {}, "Suas vozes"), minhas.length
      ? h("ul.itens", {}, minhas.map((v) => h("li", {}, h("div", {}, h("strong", {}, v.nome), h("p.miudo", {}, v.tipo === "clone" ? "Clonada de uma gravação" : `Inventada: ${v.sobre}`)),
          h("div.fila", {}, h("button", { type: "button", onclick: () => tocar(`/som/voz/${v.id}/timbre.wav`, v.nome) }, icone("toca"), "Gravação"),
            h("button", { type: "button", onclick: () => { op.voz = v.id; guardar("opcoes", op); location.hash = "criar"; } }, "Usar"),
            h("details", {}, h("summary", {}, "Mexer"), mexerVoz(v))))))
      : h("p", {}, "Nenhuma ainda. Com 40 segundos de gravação já dá para clonar.")),
    h("section.pilha", {}, h("div.pilha.junto", {}, h("h2", {}, "Vozes prontas"), h("p.miudo", {}, "Falam quase na hora. Boas para rascunho e para personagens de diálogo.")),
      h("ul.itens", {}, prontas.map((v) => { const m = modelo(v.item); return h("li", {}, h("div", {}, h("strong", {}, v.nome), h("p.miudo", {}, v.sobre), progresso(m)),
        v.pode ? h("button", { type: "button", onclick: () => { op.voz = v.id; guardar("opcoes", op); location.hash = "criar"; } }, "Usar") : (!m.andamento || m.andamento.erro) && acao(`Baixar (${tamanho(m.tamanho)})`, () => pedir("baixar", { itens: [v.item] }).then(buscar))); }))));
}
function mexerVoz(v) {
  const n = h("input", { value: v.nome, maxlength: "40" });
  const o = { modo: v.modo };
  return h("div.pilha", {}, h("label", {}, "Nome", n), v.texto && h("p.miudo", {}, `Texto de referência: “${v.texto}”`),
    escolher("Jeito de clonar", o, "modo", [["auto", "Automático (recomendado)"], ["timbre", "Só o timbre"], ["texto", "Timbre e jeito de falar"]]),
    h("div.fila", {}, acao("Guardar", async () => { await pedir("mudar-voz", { id: v.id, nome: n.value, modo: o.modo }); vista.chave = ""; await buscar(); avisar("Guardado."); }),
      acao("Apagar a voz", async () => { if (await certeza(`Apagar a voz ${v.nome}? Os áudios já feitos continuam.`)) { await pedir("apagar-voz", { id: v.id }); vista.chave = ""; await buscar(); } }, { classe: ".leve" })));
}

const ROTEIRO = "Era quase meia-noite quando o portão rangeu. O cachorro levantou a cabeça, mas não latiu. Eu desci a escada devagar, um degrau de cada vez, tentando não fazer barulho. Na cozinha, a luz estava acesa! E eu tinha certeza de que havia apagado tudo. Respirei fundo, abri a porta e vi a mesa posta para dois. Tinha café quente, pão e um bilhete com o meu nome. Quem teria entrado na minha casa só para me esperar?";

function telaClonar() {
  let gravador, fluxo, contexto, comeco, relogio;
  const parar = () => { clearInterval(relogio); fluxo?.getTracks().forEach((f) => f.stop()); contexto?.close().catch(() => {}); fluxo = contexto = null; };
  vista.sair = () => { if (gravador?.state === "recording") { gravador.onstop = null; gravador.stop(); } parar(); };
  const canal = { canal: "misto" };
  const recado = h("p", { "aria-live": "polite" });
  const area = h("div.gravador");
  async function enviar(dado) {
    if (dado.size > 600e6) return avisar("O arquivo passa de 600 MB. Corte um pedaço menor.");
    encher(area);
    recado.textContent = modelo("ouvido").pronto ? "Ouvindo a gravação e escrevendo o que foi dito. Leva menos de um minuto." : "Lendo a gravação.";
    try {
      const r = await resposta(await fetch(`/api/enviar?canal=${canal.canal}`, { method: "POST", headers: { "X-Clone": "1" }, body: dado }));
      if (location.hash === "#clonar") conferirVoz(r);
    } catch (e) { recado.textContent = ""; avisar(e.message); inicio(); }
  }
  async function gravar() {
    try {
      // Sem os filtros de chamada de vídeo, que abafam a voz e estragam o clone.
      fluxo = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false, sampleRate: 48000 } });
    } catch { return avisar("O navegador não liberou o microfone. Clique no cadeado do endereço e permita, ou envie um arquivo."); }
    const pedacos = [];
    gravador = new MediaRecorder(fluxo, { audioBitsPerSecond: 256000 });
    gravador.ondataavailable = (e) => pedacos.push(e.data);
    gravador.onstop = () => { parar(); enviar(new Blob(pedacos, { type: gravador.mimeType })); };
    contexto = new AudioContext();
    const medidor = contexto.createAnalyser(); medidor.fftSize = 1024;
    contexto.createMediaStreamSource(fluxo).connect(medidor);
    const q = new Float32Array(1024), barra = h("i"), hora = h("span.relogio", {}, "0:00");
    comeco = Date.now(); gravador.start();
    relogio = setInterval(() => {
      medidor.getFloatTimeDomainData(q);
      barra.style.width = `${Math.min(100, Math.max(...q.map(Math.abs)) * 130)}%`;
      const s = Math.floor((Date.now() - comeco) / 1000); hora.textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
    }, 80);
    encher(area, h("p.ler", {}, ROTEIRO), h("div.nivel", {}, barra), h("div.fila", {}, hora, h("button.forte", { type: "button", onclick: () => gravador.stop() }, "Terminei de ler")));
  }
  function inicio() {
    const arquivo = h("input", { type: "file", accept: "audio/*,video/*", hidden: true, onchange: (e) => e.target.files[0] && enviar(e.target.files[0]) });
    const podeGravar = !!navigator.mediaDevices?.getUserMedia;
    encher(area, h("div.fila", {}, podeGravar && acao("Gravar agora", gravar, { classe: ".forte" }), h(`button${podeGravar ? "" : ".forte"}`, { type: "button", onclick: () => arquivo.click() }, "Enviar um arquivo"), arquivo),
      !podeGravar && h("p.miudo", {}, "Neste aparelho o navegador só deixa enviar. Grave no gravador do celular e envie aqui."),
      h("details", {}, h("summary", {}, "Minha gravação só tem som em um lado"), escolher("Canal", canal, "canal", [["misto", "Os dois lados"], ["esquerdo", "Só o esquerdo"], ["direito", "Só o direito"]])));
  }
  inicio();
  pintar(h("div.estreita.pilha", {}, h("a", { href: "#vozes" }, "Voltar às vozes"), h("p.passo", {}, "Passo 1 de 2"), h("h1", {}, "Me empreste a sua voz"),
    h("p", {}, "Você lê um texto curto, de uns 40 segundos, como se contasse a história para um amigo. A emoção que você puser na leitura é a que o clone vai copiar."),
    h("p.miudo", {}, "Um quarto com cama e cortina, a um palmo do microfone, dá o melhor resultado. A gravação fica só neste computador."), recado, area,
    !modelo("ouvido").pronto && h("p.miudo", {}, "O “ouvido” ainda não foi baixado: você vai precisar escrever à mão o que foi dito. ", h("a", { href: "#ajustes" }, "Baixar em Ajustes"))));
}
function conferirVoz(r) {
  const o = { a: r.fala[0], b: r.fala[1], ta: r.timbre[0], tb: r.timbre[1] };
  const onda = h("canvas.onda", { role: "img", "aria-label": "Desenho da gravação, com o recorte marcado" });
  const texto = h("textarea", { rows: "3" }); texto.value = r.texto;
  const nome = h("input", { maxlength: "40", placeholder: "Por exemplo: Minha voz" });
  const certo = h("input", { type: "checkbox" });
  const desenhar = () => {
    const w = (onda.width = onda.clientWidth * devicePixelRatio), alt = (onda.height = 96 * devicePixelRatio), c = onda.getContext("2d"), css = getComputedStyle(document.documentElement);
    r.onda.forEach((v, i) => { const s = (i / r.onda.length) * r.duracao; c.fillStyle = css.getPropertyValue(s >= o.a && s <= o.b ? "--ambar" : s >= o.ta && s <= o.tb ? "--verde" : "--linha"); const y = Math.max(2, v * alt * 0.9); c.fillRect((i / r.onda.length) * w, (alt - y) / 2, Math.max(1, (w / r.onda.length) * 0.7), y); });
  };
  const cursor = (t, k) => deslizar(t, o, k, 0, r.duracao, 0.05, (n) => `${num(n, 2)} s`, null, desenhar);
  const som = `/som/rascunho/${r.rascunho}`;
  const parte = (a, b, n) => { tocar(`${som}#t=${a},${b}`, n); };
  const janela = new ResizeObserver(desenhar); vista.sair = () => janela.disconnect();
  pintar(h("div.estreita.pilha", {}, h("a", { href: "#vozes" }, "Voltar às vozes"), h("p.passo", {}, "Passo 2 de 2"), h("h1", {}, "Confira e dê um nome"),
    r.recados.map((x) => h("p.aviso", {}, x)), onda,
    h("p.miudo", {}, "Verde: de onde sai o timbre, para a narração. Âmbar: de onde sai o jeito de falar, para as perguntas."),
    h("label", {}, "O que é dito no trecho âmbar", texto, h("span.miudo", {}, "Precisa bater palavra por palavra. Corrija se eu ouvi errado.")),
    h("div.fila", {}, h("button", { type: "button", onclick: () => parte(o.a, o.b, "Jeito de falar") }, icone("toca"), "Ouvir o trecho âmbar"), h("button.leve", { type: "button", onclick: () => parte(o.ta, o.tb, "Timbre") }, icone("toca"), "Ouvir o verde")),
    h("details", { open: !r.ouvido }, h("summary", {}, "Escolher outros recortes"), h("div.pilha", {}, h("p.miudo", {}, "Âmbar: de 5 a 13 segundos, de preferência terminando numa pergunta. Verde: de 10 a 25 segundos."),
      cursor("Âmbar começa em", "a"), cursor("Âmbar termina em", "b"), cursor("Verde começa em", "ta"), cursor("Verde termina em", "tb"))),
    h("label", {}, "Nome da voz", nome),
    h("label.marcar", {}, certo, h("span", {}, "Esta voz é minha, ou a pessoa dona dela me autorizou a clonar.")),
    acao("Criar a voz", async () => {
      const { id } = await pedir("criar-voz", { rascunho: r.rascunho, nome: nome.value, fala: [o.a, o.b], timbre: [o.ta, o.tb], texto: texto.value, autorizo: certo.checked });
      op.voz = id; guardar("opcoes", op); if (!E.ajustes.boas_vindas) await pedir("ajustar", { boas_vindas: true });
      await buscar(); location.hash = "criar"; avisar("Voz criada. Escreva um texto para ouvir.");
    }, { classe: ".forte.grande" })));
  janela.observe(onda);
}

const IDEIAS = ["Homem de uns 40 anos, voz grave e quente, narrador de documentário, ritmo calmo, com pausas de suspense.", "Mulher de uns 35 anos, voz clara e próxima, conta histórias com calma.", "Senhor de 70 anos, voz rouca e bem-humorada, fala devagar, jeito de avô."];
function telaInventar() {
  const falta = faltam(["motor", "decodificador", "inventar"]), v = E.invento;
  const d = h("textarea", { rows: "4", placeholder: IDEIAS[0] }); d.value = v.descricao || vista.descricao || "";
  d.addEventListener("input", () => (vista.descricao = d.value));
  const nome = h("input", { maxlength: "40", placeholder: "Por exemplo: Seu Zé" });
  const criar = (t, c = ".forte") => acao(t, async () => { await pedir("inventar", { descricao: d.value }); await buscar(); }, { classe: c });
  pintar(h("div.estreita.pilha", {}, h("a", { href: "#vozes" }, "Voltar às vozes"), h("h1", {}, "Invente uma voz"),
    h("p", {}, "Descreva a pessoa: idade, tom, ritmo e jeito. A voz que sair não é de ninguém, e você pode guardar e usar sempre."),
    h("label", {}, "Como é essa voz?", d), h("div.fila", {}, IDEIAS.map((x, i) => h("button.leve", { type: "button", onclick: () => { d.value = vista.descricao = x; } }, `Ideia ${i + 1}`))),
    falta.length ? h("div.pilha", {}, h("p", {}, `Para inventar vozes falta baixar ${tamanho(soma(falta))}, uma vez só.`), falta.map((m) => m.andamento && h("div.pilha.junto", {}, h("strong", {}, m.nome), progresso(m))),
        falta.some((m) => !m.andamento || m.andamento.erro) && acao("Baixar", () => pedir("baixar", { itens: falta.map((m) => m.id) }).then(buscar), { classe: ".forte" }))
      : v.estado === "criando" ? h("p", { role: "status" }, "Criando a voz. Leva alguns minutos neste computador.") : v.estado !== "pronto" && h("div", {}, criar("Criar a voz")),
    v.estado === "erro" && h("p.aviso", {}, v.erro),
    v.estado === "pronto" && h("div.folha.pilha", {}, h("h2", {}, "Gostou?"), h("div.fila", {}, h("button.forte", { type: "button", onclick: () => tocar(`/som/rascunho/${v.rascunho}`, "Voz inventada") }, icone("toca"), "Ouvir"), criar("Tentar outra", "")),
      h("label", {}, "Nome da voz", nome), acao("Guardar esta voz", async () => { const { id } = await pedir("guardar-invento", { nome: nome.value }); op.voz = id; guardar("opcoes", op); await buscar(); location.hash = "vozes"; }))));
}

// ---------- ajustes ----------
function telaAjustes() {
  const a = E.ajustes, mudar = (o) => pedir("ajustar", o).then(buscar).catch((e) => avisar(e.message));
  const marcar = (k, t, s) => h("label.marcar", {}, h("input", { type: "checkbox", checked: a[k], onchange: (e) => mudar({ [k]: e.target.checked }) }), h("span", {}, t, h("span.miudo", {}, ` ${s}`)));
  const quantas = (k, t, max) => h("label", {}, t, h("select", { onchange: (e) => mudar({ [k]: +e.target.value }) }, Array.from({ length: max }, (_, i) => h("option", { value: String(i + 1), selected: a[k] === i + 1 }, i ? `${i + 1} tentativas` : "1 tentativa"))));
  const linhas = h("div.tabela");
  const linha = (d = { de: "", para: "" }) => linhas.append(h("div", {}, h("input", { value: d.de, placeholder: "Escrito", "aria-label": "Como está escrito" }), h("input", { value: d.para, placeholder: "Falado", "aria-label": "Como se fala" }), h("button.leve", { type: "button", onclick: (e) => e.target.parentElement.remove() }, "Tirar")));
  (a.dicionario.length ? a.dicionario : [undefined]).forEach((d) => linha(d));
  pintar(h("h1", {}, "Ajustes"), h("div.duas", {}, h("div.pilha", {},
    h("section.folha.pilha", {}, h("h2", {}, "Dicionário de pronúncia"), h("p.miudo", {}, "Para nomes e siglas que saem errados. Exemplo: BIP39 se fala “bip trinta e nove”."), linhas,
      h("div.fila", {}, h("button", { type: "button", onclick: () => linha() }, "Mais uma palavra"), acao("Guardar", async () => {
        await pedir("ajustar", { dicionario: [...linhas.children].map((l) => { const [de, para] = l.querySelectorAll("input"); return { de: de.value, para: para.value }; }).filter((d) => d.de && d.para) }); await buscar(); avisar("Dicionário guardado.");
      }, { classe: ".forte" }))),
    h("section.folha.pilha", {}, h("h2", {}, "O que está neste computador"), h("p.miudo", {}, `${tamanho(E.livre)} livres no disco. Tudo fica em ${E.pasta}.`),
      h("ul.itens", {}, E.modelos.map((m) => h("li", {}, h("div", {}, h("strong", {}, m.nome), h("p.miudo", {}, `${m.para} ${tamanho(m.tamanho)}, licença ${m.licenca}.`), progresso(m)),
        m.pronto ? acao("Apagar", async () => { if (await certeza(`Apagar ${m.nome}? Dá para baixar de novo depois.`)) { await pedir("apagar-modelo", { id: m.id }); await buscar(); } }, { classe: ".leve" })
          : (!m.andamento || m.andamento.erro) && acao("Baixar", () => pedir("baixar", { itens: [m.id] }).then(buscar))))))),
    h("div.pilha", {},
      h("section.folha.pilha", {}, h("fieldset.escolha", {}, h("legend", {}, h("h2", {}, "Força")), [["leve", "Leve", "Metade dos núcleos. Para usar o notebook enquanto isso."], ["normal", "Normal", "Deixa um núcleo livre."], ["forte", "Forte", "Usa todos. Esquenta mais."]].map(([v, t, s]) =>
        h("label", {}, h("input", { type: "radio", name: "forca", checked: a.forca === v, onchange: () => mudar({ forca: v }) }), h("span", {}, t, h("small", {}, s)))))),
      h("section.folha.pilha", {}, h("h2", {}, "Capricho"), marcar("conferir", "Conferir cada trecho.", "O ouvido escuta o clone e pede outra tentativa quando ele engole palavras."), marcar("numeros", "Escrever números por extenso.", "R$ 800 vira “oitocentos reais”."),
        quantas("tentativas_frase", "Tentativas por frase", 4), quantas("tentativas_pergunta", "Tentativas por pergunta", 5), h("p.miudo", {}, "Nas perguntas, fica a tentativa em que a voz mais sobe no fim. Você pode trocar depois.")),
      h("section.folha.pilha", {}, h("h2", {}, "Usar no celular"), E.celular
        ? [h("p", {}, "Na mesma Wi-Fi, abra ", h("strong", {}, E.celular.endereco), " e digite o código:"), h("p.relogio", {}, E.celular.codigo), h("p.miudo", {}, "O código serve para um aparelho e muda depois de usado.")]
        : h("p", {}, E.local ? "Feche a janela preta e abra o arquivo ligar-com-celular.cmd. O endereço e o código aparecem aqui." : "Este aparelho já está ligado ao computador.")),
      h("p.miudo", {}, `Versão ${E.versao}`))));
}

// ---------- entrada ----------
function telaBoasVindas() {
  const falta = faltam(ESSENCIAL), baixando = falta.some((m) => m.andamento && !m.andamento.erro), temVoz = E.vozes.some((v) => v.tipo !== "pronta");
  const pular = acao("Pular e explorar sozinho", async () => { await pedir("ajustar", { boas_vindas: true }); await buscar(); location.hash = "criar"; }, { classe: ".leve" });
  const corpo = falta.length
    ? [h("p.passo", {}, "Primeiro"), h("h1", {}, "Seu estúdio de voz, dentro do seu computador"), h("p", {}, "Você escreve, e a sua voz fala. A gravação, os textos e os áudios ficam aqui: nada é enviado para a internet."),
        h("p", {}, `Antes, preciso baixar o motor e os modelos: ${tamanho(soma(falta))}, uma vez só. Se a internet cair, continuo de onde parei.`),
        falta.filter((m) => m.andamento).map((m) => h("div.pilha.junto", {}, h("strong", {}, m.nome), progresso(m))),
        baixando ? h("p.miudo", { role: "status" }, "Pode deixar esta página aberta e fazer outra coisa.") : acao("Baixar e começar", () => pedir("baixar", { itens: falta.map((m) => m.id) }).then(buscar), { classe: ".forte.grande" })]
    : [h("p.passo", {}, "Agora"), h("h1", {}, "Tudo pronto. Falta a sua voz"), h("p", {}, "Você lê um texto de 40 segundos, e eu aprendo o seu timbre e o seu jeito de perguntar."), h("a.botao.forte", { href: "#clonar" }, "Gravar a minha voz")];
  if (!falta.length && temVoz) { pedir("ajustar", { boas_vindas: true }).then(buscar); location.hash = "criar"; }
  pintar(h("div.estreita.pilha", {}, corpo, h("div", {}, pular)));
}
function telaCodigo() {
  E = null; $("#abas").replaceChildren();
  if ($("#codigo")) return;
  const c = h("input", { id: "codigo", inputmode: "numeric", autocomplete: "one-time-code", maxlength: "7" });
  pintar(h("form.estreita.pilha", { onsubmit: async (e) => { e.preventDefault(); try { await pedir("entrar", { codigo: c.value }); vista = {}; await buscar(); } catch (er) { avisar(er.message); } } },
    h("h1", {}, "Digite o código"), h("p", {}, "São seis números. Eles aparecem no computador, na janela preta e na tela Ajustes."), h("label", {}, "Código", c), h("button.forte.grande", {}, "Entrar")));
  c.focus();
}

// ---------- caminho entre as telas ----------
const andar = (ids) => ids.map((m) => [m.id, m.pronto, m.andamento && [m.andamento.erro, Math.round(m.andamento.feito / 5e6)]]);
const TELAS = {
  // [função, do que a tela depende: só redesenha quando isso muda]
  criar: [telaCriar, () => [E.vozes]], audios: [telaAudios, () => [E.audios, E.vozes]], audio: [telaAudio, (id) => [E.audios.find((a) => a.id === id)]],
  vozes: [telaVozes, () => [E.vozes, andar(E.modelos)]], clonar: [telaClonar, () => []], inventar: [telaInventar, () => [E.invento, andar(E.modelos)]],
  ajustes: [telaAjustes, () => [E.ajustes, andar(E.modelos), E.celular]], "boas-vindas": [telaBoasVindas, () => [andar(E.modelos), E.vozes.length]],
};
function mostrar() {
  if (!E) return;
  let [nome, id] = location.hash.slice(1).split("/");
  if (!TELAS[nome]) nome = "criar";
  if (!E.ajustes.boas_vindas && nome === "criar" && !E.vozes.some((v) => v.tipo !== "pronta")) nome = "boas-vindas";
  const ativos = E.audios.filter(trabalhando).length;
  const aba = { audio: "audios", clonar: "vozes", inventar: "vozes" }[nome] || nome;
  $("#abas").replaceChildren(...[["criar", "Criar"], ["audios", "Áudios"], ["vozes", "Vozes"], ["ajustes", "Ajustes"]].map(([k, t]) => h("a", { href: `#${k}`, "aria-current": k === aba && "page" }, t, k === "audios" && ativos ? h("b", {}, ` ${ativos}`) : "")));
  const [desenhar, depende] = TELAS[nome], chave = `${nome}/${id || ""}`, assinatura = JSON.stringify(depende(id));
  if (vista.chave !== chave) {
    vista.sair?.();
    vista = { chave, assinatura };
    desenhar(id);
    scrollTo(0, 0);
  } else if (vista.assinatura !== assinatura) {
    // Não apaga o que a pessoa está digitando nem fecha o que ela abriu: espera ela sair do campo.
    const ativo = document.activeElement;
    if (vista.editando || (tela.contains(ativo) && ativo.matches("textarea, input:not([type=checkbox], [type=radio]), select")) || tela.querySelector("details[open]")) {
      vista.aoMudar?.();
      return;
    }
    vista.assinatura = assinatura;
    desenhar(id);
  } else vista.aoMudar && vista.modelos !== JSON.stringify(andar(E.modelos)) && vista.aoMudar();
  vista.modelos = JSON.stringify(andar(E.modelos));
}
let buscando;
async function buscar() {
  clearTimeout(buscando);
  try {
    E = await resposta(await fetch("/api/estado"));
    if ($("#aviso").dataset.fora) { delete $("#aviso").dataset.fora; $("#aviso").textContent = ""; }
    mostrar();
  } catch (e) {
    if (e instanceof TypeError) { $("#aviso").textContent = "O programa foi fechado. Abra o ligar.cmd de novo."; $("#aviso").dataset.fora = "1"; } else if (E) console.error(e);
  }
  const mexendo = E && (E.audios.some(trabalhando) || E.modelos.some((m) => m.andamento && !m.andamento.erro) || E.invento.estado === "criando");
  buscando = setTimeout(buscar, document.hidden ? 5000 : mexendo ? 1000 : 3000);
}
addEventListener("hashchange", mostrar);
buscar();
