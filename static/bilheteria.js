"use strict";

function consultar(container, url, intervalo, atualizar) {
  const aviso = container.querySelector("[data-erro]");
  async function ler() {
    try {
      const resposta = await fetch(url, {cache: "no-store", signal: AbortSignal.timeout(5000)});
      if (!resposta.ok) throw new Error("Consulta indisponível");
      const dados = await resposta.json();
      aviso.hidden = true;
      if (atualizar(dados) === false) return;
    } catch {
      aviso.hidden = false;
    }
    setTimeout(ler, intervalo);
  }
  ler();
}

function escrever(elemento, texto) {
  const valor = String(texto);
  if (elemento.textContent !== valor) elemento.textContent = valor;
}

const rastreio = document.querySelector("[data-status-url]");
if (rastreio) {
  consultar(rastreio, rastreio.dataset.statusUrl, 750, (dados) => {
    const lista = rastreio.querySelector("[data-lista]");
    escrever(rastreio.querySelector("[data-rotulo]"), dados.rotulo);
    rastreio.querySelector("[data-reserva]").hidden = !dados.reserva_liberada;
    rastreio.querySelector("[data-ingressos]").hidden = !dados.ingressos.length;
    if (lista.childElementCount !== dados.ingressos.length) {
      lista.replaceChildren(...dados.ingressos.map(({codigo, numero, emitido_em, status}) => {
        const item = document.createElement("li");
        const titulo = document.createElement("strong");
        const identificador = document.createElement("code");
        const data = document.createElement("small");
        titulo.textContent = `Ingresso ${numero} · ${status === "EMITIDO" ? "Emitido" : status}`;
        identificador.textContent = codigo;
        data.textContent = new Date(emitido_em).toLocaleString("pt-BR");
        item.append(titulo, identificador, data);
        return item;
      }));
    }
    return !dados.terminal;
  });
}

const painel = document.querySelector("[data-painel-url]");
if (painel) {
  let comprasExibidas = "";
  consultar(painel, painel.dataset.painelUrl, 1500, ({metricas, compras}) => {
    for (const indicador of painel.querySelectorAll("[data-metrica]")) {
      escrever(indicador, metricas[indicador.dataset.metrica]);
    }
    const assinatura = JSON.stringify(compras);
    if (comprasExibidas === assinatura) return;
    comprasExibidas = assinatura;
    painel.querySelector("[data-vazio]").hidden = compras.length !== 0;
    painel.querySelector("[data-compras]").replaceChildren(...compras.map((compra) => {
      const linha = document.createElement("tr");
      linha.insertCell().textContent = compra.evento;
      linha.insertCell().textContent = compra.quantidade;
      linha.insertCell().textContent = compra.status;
      linha.insertCell().textContent = new Date(compra.criada_em).toLocaleTimeString("pt-BR");
      const link = document.createElement("a");
      link.href = `/compras/${encodeURIComponent(compra.codigo)}/`;
      link.textContent = "Acompanhar";
      linha.insertCell().append(link);
      return linha;
    }));
  });
}
