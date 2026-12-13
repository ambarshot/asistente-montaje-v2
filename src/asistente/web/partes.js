// Vistas «Partes y guion» y «Visionado» (Fase 8): el parte de script pasado a tabla y las notas de cada clip.
"use strict";

(function () {
  const { t } = window.i18n;
  const { $, api, mostrarAviso, ocultarAviso, anunciar, formatoNumero } = window.comun;
  const NOTAS = [["", t("web.partes.nota-del-parte")], ["buena", t("web.partes.buena")], ["mala", t("web.partes.mala")], ["dudosa", t("web.partes.dudosa")]];
  const estado = { revisada: null };

  function textoNota(nota) {
    return NOTAS.find(([valor]) => valor === nota && valor)?.[1].toLocaleLowerCase() || nota;
  }

  function fallo(r, texto) {
    mostrarAviso((r.datos && r.datos.mensaje) || texto, (r.datos && r.datos.detalle) || "");
  }

  function celda(texto, clase) {
    const td = document.createElement("td");
    td.textContent = texto || "";
    if (clase) td.className = clase;
    return td;
  }

  // ---------- Partes y guion ----------
  async function entrarPartes(proyecto) {
    ocultarAviso();
    $("partes-titulo").textContent = proyecto ? t("web.partes.parte-proyecto", { nombre: proyecto.nombre }) : t("web.html.partes-y-guion");
    $("partes-copiado").textContent = "";
    $("parte-revision").hidden = true;
    estado.revisada = null;
    if (!$("partes-prompt").value) {
      const r = await api("GET", "/api/partes/prompt");
      if (r.ok) $("partes-prompt").value = r.datos.texto;
    }
  }

  async function copiarPrompt() {
    const texto = $("partes-prompt").value;
    let copiado = false;
    try {
      await navigator.clipboard.writeText(texto);
      copiado = true;
    } catch (_) {
      const area = $("partes-prompt");
      area.closest("details").open = true;
      area.select();
      try { copiado = document.execCommand("copy"); } catch (__) { copiado = false; }
    }
    $("partes-copiado").textContent = copiado
      ? t("web.partes.prompt-copiado")
      : t("web.partes.prompt-no-copiado");
  }

  async function descargarPlantilla(evento) {
    const formato = evento.currentTarget.dataset.plantilla;
    const r = await api("POST", "/api/partes/plantilla", { formato });
    if (!r.ok) { fallo(r, t("web.partes.plantilla-no-creada")); return; }
    $("partes-copiado").textContent = r.datos.ya_estaba
      ? t("web.partes.plantilla-existe", { ruta: r.datos.ruta })
      : t("web.partes.plantilla-creada", { ruta: r.datos.ruta });
  }

  async function elegirTabla() {
    const elegir = window.pywebview && window.pywebview.api && window.pywebview.api.elegir_tabla;
    if (!elegir) { $("parte-ruta").focus(); return; }
    const ruta = await elegir();
    if (ruta) { $("parte-ruta").value = ruta; await revisar(); }
  }

  function pintarRevision(d) {
    const graves = d.avisos.filter((a) => a.grave);
    const otros = d.avisos.filter((a) => !a.grave);
    const partes = [t("web.partes.filas-leidas", { valor: formatoNumero.format(d.filas) }),
      t("web.partes.clips-en-proyecto", { valor: formatoNumero.format(d.emparejadas.length) })];
    if (d.ignoradas) partes.push(t("web.partes.clips-saltados", { valor: formatoNumero.format(d.ignoradas) }));
    $("parte-resumen").textContent = d.graves ? t("web.partes.tabla-no-valida") : `${partes.join(", ")}.`;
    const lista = [...graves, ...otros].map((a) => {
      const li = document.createElement("li");
      li.textContent = a.fila ? t("web.partes.aviso-fila", { fila: a.fila, texto: a.texto }) : a.texto;
      return li;
    });
    $("parte-avisos").replaceChildren(...lista);
    $("parte-avisos").hidden = $("parte-avisos-titulo").hidden = lista.length === 0;
    $("parte-filas").replaceChildren(...d.emparejadas.map((e) => {
      const tr = document.createElement("tr");
      tr.append(celda(String(e.fila), "num"), celda(e.clip), celda(e.sonido), celda(e.escena), celda(e.plano),
        celda(e.toma), celda(textoNota(e.valoracion)), celda(e.dudoso));
      return tr;
    }));
    $("parte-tabla").hidden = d.emparejadas.length === 0;
    const usable = !d.graves && d.emparejadas.length > 0;
    $("parte-usar").hidden = !usable;
    const otro = usable && d.de_otro_parte > 0;
    $("parte-sustituir").hidden = $("parte-otro").hidden = !otro;
    $("parte-otro").textContent = otro
      ? t("web.partes.otro-parte", { valor: formatoNumero.format(d.de_otro_parte) })
      : "";
    $("parte-estado").textContent = "";
    $("parte-revision").hidden = false;
    $("parte-revision-titulo").focus();
  }

  async function revisar(evento) {
    if (evento) evento.preventDefault();
    const ruta = $("parte-ruta").value.trim();
    if (!ruta) { anunciar(t("web.partes.falta-tabla")); $("parte-ruta").focus(); return; }
    ocultarAviso();
    const r = await api("POST", "/api/partes/revisar", { ruta });
    if (!r.ok) { fallo(r, t("web.partes.tabla-no-leida")); return; }
    estado.revisada = ruta;
    pintarRevision(r.datos);
  }

  async function revisarPegado(evento) {
    evento.preventDefault();
    const texto = $("parte-texto").value;
    if (!texto.trim()) { anunciar(t("web.partes.sin-texto-pegado")); $("parte-texto").focus(); return; }
    ocultarAviso();
    const r = await api("POST", "/api/partes/pegar", { texto });
    if (!r.ok) { fallo(r, t("web.partes.texto-pegado-no-leido")); return; }
    $("parte-ruta").value = r.datos.ruta;
    await revisar();
  }

  async function usar(evento) {
    if (!estado.revisada) return;
    const boton = evento.currentTarget;
    const sustituir = boton.id === "parte-sustituir";
    boton.disabled = true;
    try {
      const r = await api("POST", "/api/partes/usar", { ruta: estado.revisada, sustituir });
      if (!r.ok) { fallo(r, t("web.partes.parte-no-usado")); return; }
      $("parte-estado").textContent = r.datos.guardadas
        ? t("web.partes.parte-usado", { valor: formatoNumero.format(r.datos.guardadas) })
        : t("web.partes.parte-no-guardado");
    } finally {
      boton.disabled = false;
    }
  }

  // ---------- Visionado ----------
  function filaVisionado(f) {
    const tr = document.createElement("tr");
    tr.dataset.clip = f.clip;
    const etiqueta = [f.escena && t("web.partes.escena", { escena: f.escena }), f.plano && t("web.partes.plano", { plano: f.plano }), f.toma && t("web.partes.toma", { toma: f.toma })].filter(Boolean).join(", ");
    const parte = [textoNota(f.nota_parte), f.notas_parte].filter(Boolean).join(" — ");
    const th = document.createElement("th");
    th.scope = "row";
    th.textContent = f.nombre;
    const select = document.createElement("select");
    select.setAttribute("aria-label", t("web.partes.nota-de-clip", { nombre: f.nombre }));
    for (const [valor, texto] of NOTAS) select.add(new Option(texto, valor, false, valor === f.nota_manual));
    const comentario = document.createElement("input");
    comentario.type = "text";
    comentario.value = f.comentario;
    comentario.maxLength = 2000;
    comentario.setAttribute("aria-label", t("web.partes.comentario-de-clip", { nombre: f.nombre }));
    const guardar = () => guardarNota(tr, select, comentario, f.nombre);
    select.addEventListener("change", guardar);
    comentario.addEventListener("change", guardar);
    const tdNota = document.createElement("td");
    tdNota.append(select);
    const tdComentario = document.createElement("td");
    tdComentario.append(comentario);
    tr.append(th, celda(f.duracion, "num"), celda(etiqueta), celda(parte), tdNota, tdComentario);
    return tr;
  }

  async function guardarNota(tr, select, comentario, nombre) {
    const r = await api("POST", "/api/visionado/nota", { clip: tr.dataset.clip, nota: select.value, comentario: comentario.value });
    if (!r.ok) { fallo(r, t("web.partes.nota-no-guardada", { nombre })); return; }
    $("visionado-estado").textContent = t("web.partes.nota-guardada", {
      nombre,
      valor: r.datos.nota ? `, ${textoNota(r.datos.nota)}` : "",
      valor3: r.datos.de === "parte" ? t("web.partes.nota-origen-parte") : "",
    });
  }

  async function cargarVisionado() {
    const r = await api("GET", "/api/visionado");
    if (!r.ok) { fallo(r, t("web.partes.no-lee-clips")); return; }
    $("visionado-filas").replaceChildren(...r.datos.map(filaVisionado));
    $("visionado-tabla").hidden = r.datos.length === 0;
    if (r.datos.length === 0) $("visionado-estado").textContent = t("web.partes.sin-videos");
  }

  async function entrarVisionado(proyecto) {
    ocultarAviso();
    $("visionado-titulo").textContent = proyecto ? t("web.partes.visionado-proyecto", { nombre: proyecto.nombre }) : t("web.html.visionado");
    $("visionado-estado").textContent = "";
    await cargarVisionado();
  }

  async function exportarHoja() {
    const r = await api("POST", "/api/visionado/hoja");
    if (!r.ok) { fallo(r, t("web.partes.hoja-no-creada")); return; }
    $("visionado-estado").textContent = t("web.partes.hoja-creada", { ruta: r.datos.ruta });
  }

  async function importarHoja() {
    const elegir = window.pywebview && window.pywebview.api && window.pywebview.api.elegir_tabla;
    if (!elegir) { mostrarAviso(t("web.partes.selector-no-disponible"), ""); return; }
    const ruta = await elegir();
    if (!ruta) return;
    const r = await api("POST", "/api/visionado/hoja/importar", { ruta });
    if (!r.ok) { fallo(r, t("web.partes.hoja-no-leida")); return; }
    const d = r.datos;
    const partes = [t("web.partes.notas-cambiadas", { valor: formatoNumero.format(d.cambiadas) })];
    if (d.desconocidos.length) partes.push(t("web.partes.clips-desconocidos", { valor: d.desconocidos.join(", ") }));
    partes.push(...d.avisos);
    await cargarVisionado();
    $("visionado-estado").textContent = partes.join(" ");
  }

  $("partes-copiar").addEventListener("click", copiarPrompt);
  $("form-pegar").addEventListener("submit", revisarPegado);
  for (const b of document.querySelectorAll("[data-plantilla]")) b.addEventListener("click", descargarPlantilla);
  $("parte-elegir").addEventListener("click", elegirTabla);
  $("form-parte").addEventListener("submit", revisar);
  $("parte-usar").addEventListener("click", usar);
  $("parte-sustituir").addEventListener("click", usar);
  $("hoja-exportar").addEventListener("click", exportarHoja);
  $("hoja-importar").addEventListener("click", importarHoja);
  $("form-visionado").addEventListener("submit", (e) => e.preventDefault());
  window.partes = { entrarPartes, entrarVisionado };
})();
