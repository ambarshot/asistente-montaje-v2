// Vistas «Partes y guion» y «Visionado» (Fase 8): el parte de script pasado a tabla y las notas de cada clip.
"use strict";

(function () {
  const { $, api, mostrarAviso, ocultarAviso, anunciar, formatoNumero } = window.comun;
  const NOTAS = [["", "— (la del parte)"], ["buena", "Buena"], ["mala", "Mala"], ["dudosa", "Dudosa"]];
  const estado = { revisada: null };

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
    $("partes-titulo").textContent = proyecto ? `Partes y guion de «${proyecto.nombre}»` : "Partes y guion";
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
      ? "Copiado. Pégalo en tu IA junto con las fotos o el PDF del parte. Si te da un Excel, elígelo abajo; si te da texto, pégalo en el cuadro."
      : "No he podido copiarlo solo: el texto está seleccionado abajo, cópialo con Ctrl+C.";
  }

  async function descargarPlantilla(evento) {
    const formato = evento.currentTarget.dataset.plantilla;
    const r = await api("POST", "/api/partes/plantilla", { formato });
    if (!r.ok) { fallo(r, "No he podido crear la plantilla."); return; }
    $("partes-copiado").textContent = r.datos.ya_estaba
      ? `La plantilla ya estaba en ${r.datos.ruta}: la he dejado como estaba (por si ya la has rellenado). He abierto su carpeta.`
      : `Plantilla guardada en ${r.datos.ruta}. He abierto su carpeta.`;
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
    const partes = [`${formatoNumero.format(d.filas)} filas leídas`,
      `${formatoNumero.format(d.emparejadas.length)} con su clip en este proyecto`];
    if (d.ignoradas) partes.push(`${formatoNumero.format(d.ignoradas)} de clips que no están (se ignoran)`);
    $("parte-resumen").textContent = d.graves ? "No puedo usar esta tabla todavía." : `${partes.join(", ")}.`;
    const lista = [...graves, ...otros].map((a) => {
      const li = document.createElement("li");
      li.textContent = a.fila ? `Fila ${a.fila}: ${a.texto}` : a.texto;
      return li;
    });
    $("parte-avisos").replaceChildren(...lista);
    $("parte-avisos").hidden = $("parte-avisos-titulo").hidden = lista.length === 0;
    $("parte-filas").replaceChildren(...d.emparejadas.map((e) => {
      const tr = document.createElement("tr");
      tr.append(celda(String(e.fila), "num"), celda(e.clip), celda(e.sonido), celda(e.escena), celda(e.plano),
        celda(e.toma), celda(e.valoracion), celda(e.dudoso));
      return tr;
    }));
    $("parte-tabla").hidden = d.emparejadas.length === 0;
    const usable = !d.graves && d.emparejadas.length > 0;
    $("parte-usar").hidden = !usable;
    const otro = usable && d.de_otro_parte > 0;
    $("parte-sustituir").hidden = $("parte-otro").hidden = !otro;
    $("parte-otro").textContent = otro
      ? `${formatoNumero.format(d.de_otro_parte)} clips tienen datos de otro parte (otra jornada). Con «Usar este parte» se quedan; con «Sustituir el parte anterior» se borran (tus notas de Visionado se quedan siempre).`
      : "";
    $("parte-estado").textContent = "";
    $("parte-revision").hidden = false;
    $("parte-revision-titulo").focus();
  }

  async function revisar(evento) {
    if (evento) evento.preventDefault();
    const ruta = $("parte-ruta").value.trim();
    if (!ruta) { anunciar("Escribe la ruta de la tabla o pulsa «Elegir tabla…»."); $("parte-ruta").focus(); return; }
    ocultarAviso();
    const r = await api("POST", "/api/partes/revisar", { ruta });
    if (!r.ok) { fallo(r, "No he podido leer la tabla."); return; }
    estado.revisada = ruta;
    pintarRevision(r.datos);
  }

  async function revisarPegado(evento) {
    evento.preventDefault();
    const texto = $("parte-texto").value;
    if (!texto.trim()) { anunciar("Pega primero la tabla que te ha dado tu IA."); $("parte-texto").focus(); return; }
    ocultarAviso();
    const r = await api("POST", "/api/partes/pegar", { texto });
    if (!r.ok) { fallo(r, "No he podido leer el texto pegado."); return; }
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
      if (!r.ok) { fallo(r, "No he podido usar el parte."); return; }
      $("parte-estado").textContent = r.datos.guardadas
        ? `Hecho: ${formatoNumero.format(r.datos.guardadas)} clips con su escena, plano, toma y nota. Tus notas de Visionado se respetan. Pulsa Empezar en Preparar para crear el «03_Assembly».`
        : "No he guardado nada: revisa lo que no cuadra.";
    } finally {
      boton.disabled = false;
    }
  }

  // ---------- Visionado ----------
  function filaVisionado(f) {
    const tr = document.createElement("tr");
    tr.dataset.clip = f.clip;
    const etiqueta = [f.escena && `Esc ${f.escena}`, f.plano && `Pl ${f.plano}`, f.toma && `T ${f.toma}`].filter(Boolean).join(", ");
    const parte = [f.nota_parte, f.notas_parte].filter(Boolean).join(" — ");
    const th = document.createElement("th");
    th.scope = "row";
    th.textContent = f.nombre;
    const select = document.createElement("select");
    select.setAttribute("aria-label", `Mi nota de ${f.nombre}`);
    for (const [valor, texto] of NOTAS) select.add(new Option(texto, valor, false, valor === f.nota_manual));
    const comentario = document.createElement("input");
    comentario.type = "text";
    comentario.value = f.comentario;
    comentario.maxLength = 2000;
    comentario.setAttribute("aria-label", `Comentario de ${f.nombre}`);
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
    if (!r.ok) { fallo(r, `No he podido guardar la nota de ${nombre}.`); return; }
    $("visionado-estado").textContent = `Guardado: ${nombre}${r.datos.nota ? `, ${r.datos.nota}` : ""}${r.datos.de === "parte" ? " (la del parte)" : ""}.`;
  }

  async function cargarVisionado() {
    const r = await api("GET", "/api/visionado");
    if (!r.ok) { fallo(r, "No he podido leer los clips."); return; }
    $("visionado-filas").replaceChildren(...r.datos.map(filaVisionado));
    $("visionado-tabla").hidden = r.datos.length === 0;
    if (r.datos.length === 0) $("visionado-estado").textContent = "Todavía no hay vídeos en el proyecto: impórtalos primero.";
  }

  async function entrarVisionado(proyecto) {
    ocultarAviso();
    $("visionado-titulo").textContent = proyecto ? `Visionado de «${proyecto.nombre}»` : "Visionado";
    $("visionado-estado").textContent = "";
    await cargarVisionado();
  }

  async function exportarHoja() {
    const r = await api("POST", "/api/visionado/hoja");
    if (!r.ok) { fallo(r, "No he podido crear la hoja."); return; }
    $("visionado-estado").textContent = `Hoja guardada en ${r.datos.ruta} (he abierto su carpeta). Rellena «Mi nota» y «Comentario», guárdala y pulsa «Traer las notas de Excel…».`;
  }

  async function importarHoja() {
    const elegir = window.pywebview && window.pywebview.api && window.pywebview.api.elegir_tabla;
    if (!elegir) { mostrarAviso("Aquí no puedo abrir el selector de archivos.", ""); return; }
    const ruta = await elegir();
    if (!ruta) return;
    const r = await api("POST", "/api/visionado/hoja/importar", { ruta });
    if (!r.ok) { fallo(r, "No he podido leer la hoja."); return; }
    const d = r.datos;
    const partes = [`${formatoNumero.format(d.cambiadas)} notas cambiadas.`];
    if (d.desconocidos.length) partes.push(`No conozco: ${d.desconocidos.join(", ")}.`);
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
