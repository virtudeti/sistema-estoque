/**
 * importador.mjs
 * ---------------------------------------------------------------------
 * MIGRAÇÃO: tradução para Node.js do antigo `importador.py` (Python).
 * A lógica, as regras e as mensagens de erro são as mesmas da versão
 * Python, para que o comportamento da tela "Importar" não mude.
 * O original está guardado em `versao/python-flask/importador.py`.
 *
 * Leitura de arquivos CSV / XLSX e gravação no PostgreSQL.
 *
 * Como funciona:
 *   1. O arquivo é lido (CSV ou XLSX; no XLSX, cada aba é processada).
 *   2. O cabeçalho é localizado e os nomes das colunas são "normalizados"
 *      (sem acento, minúsculas), então "Qtd Saída" vira "qtd_saida".
 *   3. A tabela de destino é escolhida pelo usuário ou detectada pelas colunas.
 *   4. Só as colunas reconhecidas são gravadas; o resto é ignorado (ex.: ID, Total Real).
 *
 * MANUTENÇÃO:
 *   - Para aceitar novos nomes de coluna, edite o objeto TABELAS abaixo.
 *   - Para criar uma tabela nova importável, adicione uma entrada em TABELAS
 *     (a tela de importação e o modelo CSV passam a mostrá-la sozinhos).
 *   - Bibliotecas usadas:
 *       csv-parse -> leitura de CSV (substitui o módulo `csv` do Python)
 *       exceljs   -> leitura de XLSX (substitui o `openpyxl` do Python)
 * ---------------------------------------------------------------------
 */
import { parse as lerCsvBruto } from "csv-parse/sync";
import ExcelJS from "exceljs";

// ---------------------------------------------------------------------
// Configuração das tabelas (nomes de colunas iguais aos do banco/templates)
//   rotulo       -> nome exibido na tela
//   tabela       -> nome da tabela no PostgreSQL
//   colunas      -> colunas que podem ser importadas (nesta ordem no modelo)
//   obrigatorias -> linha sem esses campos é ignorada
//   inteiras     -> {coluna: valor usado quando a célula está vazia}
//   apelidos     -> outros nomes de cabeçalho aceitos para cada coluna
//   dica_aba     -> trecho do nome da aba que sugere esta tabela
// (Conteúdo idêntico ao dicionário TABELAS do importador.py.)
// ---------------------------------------------------------------------
export const TABELAS = {
  equipamentos: {
    rotulo: "Equipamentos (estoque)",
    tabela: "equipamentos",
    colunas: ["equipamento", "modelo", "qtd_atual", "qtd_entrada", "qtd_saida", "observacao"],
    obrigatorias: ["equipamento"],
    inteiras: { qtd_atual: 0, qtd_entrada: 0, qtd_saida: 0 },
    apelidos: {
      equipamento: ["nome_do_equipamento", "item"],
      qtd_atual: ["quantidade_atual", "atual"],
      qtd_entrada: ["quantidade_entrada", "entrada"],
      qtd_saida: ["quantidade_saida", "saida"],
      observacao: ["obs", "observacoes"],
    },
    dica_aba: ["equipamento"],
  },
  linhas: {
    rotulo: "Linhas telefônicas",
    tabela: "linhas_telefonicas",
    colunas: ["linha", "situacao", "tipo_chip", "unidade", "setor", "funcao", "nome_funcionario"],
    obrigatorias: ["linha"],
    inteiras: {},
    apelidos: {
      linha: ["numero", "telefone", "n_linha"],
      situacao: ["status"],
      tipo_chip: ["tipo_de_chip", "chip"],
      nome_funcionario: ["funcionario", "nome_do_funcionario", "responsavel"],
    },
    dica_aba: ["linha", "telefon"],
  },
  computadores: {
    rotulo: "Notebooks / Desktops",
    tabela: "notebooks_desktops",
    colunas: [
      "setor",
      "modelo",
      "memoria",
      "armazenamento",
      "processador",
      "os",
      "nome",
      "numero_serie",
      "patrimonio",
    ],
    obrigatorias: [],
    inteiras: {},
    apelidos: {
      memoria: ["ram"],
      armazenamento: ["hd", "ssd", "disco"],
      os: ["sistema_operacional", "so"],
      nome: ["nome_maquina", "nome_da_maquina", "hostname"],
      numero_serie: ["n_de_serie", "no_de_serie", "num_serie", "serie", "serial", "service_tag"],
      patrimonio: ["n_patrimonio", "no_patrimonio", "tag", "identificacao", "id_equipamento"],
    },
    dica_aba: ["notebook", "desktop", "computador"],
  },
  impressoras: {
    rotulo: "Impressoras",
    tabela: "impressoras",
    colunas: ["modelo", "local", "ip", "alugada_unidade", "qt_local", "observacao"],
    obrigatorias: ["modelo"],
    inteiras: { qt_local: 1 },
    apelidos: {
      alugada_unidade: ["alugada", "tipo"],
      qt_local: ["qtd_local", "quantidade"],
      observacao: ["obs", "observacoes"],
    },
    dica_aba: ["impress"],
  },
};

export const MAX_ERROS_EXIBIDOS = 15;

// Quantidade de linhas por INSERT ao gravar (igual ao page_size=500 do Python).
const LINHAS_POR_INSERT = 500;

/**
 * Erro de "dados inválidos" do importador.
 * Equivale ao ValueError do Python: a rota /importar mostra a mensagem
 * na tela em vez de devolver erro 500.
 */
export class ErroImportacao extends Error {}

// ---------------------------------------------------------------------
// Utilitários
// ---------------------------------------------------------------------

/** 'Qtd Saída' -> 'qtd_saida' (sem acento, minúsculo, separado por _). */
export function normalizar(texto) {
  const semAcento = String(texto)
    .normalize("NFKD")
    .replace(/[^\x00-\x7f]/g, ""); // mesmo efeito do .encode("ascii", "ignore") do Python
  return semAcento
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
}

/** Devolve {nome_normalizado_do_cabecalho: coluna_do_banco} para uma tabela. */
function mapaApelidos(chave) {
  const cfg = TABELAS[chave];
  const mapa = {};
  for (const coluna of cfg.colunas) {
    mapa[coluna] = coluna;
    for (const apelido of cfg.apelidos[coluna] ?? []) {
      if (!(apelido in mapa)) mapa[apelido] = coluna; // igual ao setdefault do Python
    }
  }
  return mapa;
}

const MAPAS = Object.fromEntries(Object.keys(TABELAS).map((chave) => [chave, mapaApelidos(chave)]));

/** Formata uma data como dd/mm/aaaa (as datas do Excel chegam em UTC). */
function formatarData(data) {
  const dia = String(data.getUTCDate()).padStart(2, "0");
  const mes = String(data.getUTCMonth() + 1).padStart(2, "0");
  return `${dia}/${mes}/${data.getUTCFullYear()}`;
}

/** Converte a célula em texto limpo; vazio e '-' viram null. */
export function valorTexto(v) {
  if (v === null || v === undefined) return null;
  if (v instanceof Date) return formatarData(v);
  // Em JavaScript, 8199999999.0 já vira "8199999999" ao converter para texto.
  if (typeof v === "boolean") return v ? "True" : "False"; // mesmo texto que o Python gerava
  const texto = String(v).trim();
  return texto === "" || texto === "-" ? null : texto;
}

// Formato numérico aceito pelo float() do Python (ex.: "10", "3.0", "1e3").
const PADRAO_NUMERO = /^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$/;

/** Converte para inteiro >= 0. Vazio usa o valor padrão. */
export function valorInteiro(v, padrao) {
  const texto = valorTexto(v);
  if (texto === null) return padrao;
  const limpo = texto.replace(/,/g, ".");
  if (!PADRAO_NUMERO.test(limpo)) throw new ErroImportacao(`'${texto}' não é um número`);
  const numero = Number(limpo);
  if (!Number.isInteger(numero)) throw new ErroImportacao(`'${texto}' não é um número inteiro`);
  if (numero < 0) throw new ErroImportacao(`'${texto}' é negativo`);
  return numero;
}

// ---------------------------------------------------------------------
// Leitura dos arquivos
// ---------------------------------------------------------------------

/** Tenta UTF-8 (com ou sem BOM) e, se falhar, Windows-1252 (padrão do Excel no Brasil). */
function decodificar(dados) {
  try {
    // fatal: true faz a leitura falhar se o arquivo não for UTF-8 válido.
    return new TextDecoder("utf-8", { fatal: true }).decode(dados);
  } catch {
    // windows-1252 aceita qualquer byte, então cobre também o latin-1 do Python.
    return new TextDecoder("windows-1252").decode(dados);
  }
}

function lerCsv(dados) {
  const texto = decodificar(dados);
  const primeira = texto.split("\n", 1)[0];
  // O separador é o caractere mais frequente no cabeçalho (empate: vale a ordem ; , tab |).
  let separador = ";";
  let maior = 0;
  for (const candidato of [";", ",", "\t", "|"]) {
    const quantidade = primeira.split(candidato).length - 1;
    if (quantidade > maior) {
      separador = candidato;
      maior = quantidade;
    }
  }
  const linhas = lerCsvBruto(texto, {
    delimiter: separador,
    relax_column_count: true, // linhas podem ter números diferentes de colunas
    relax_quotes: true, // aspas "soltas" no meio do texto não quebram a leitura
    skip_empty_lines: false,
  });
  return [["CSV", linhas]];
}

/**
 * Converte o valor de uma célula do exceljs no valor "puro" que ela mostra
 * (equivale ao data_only=True do openpyxl: fórmulas viram o resultado calculado).
 */
function valorCelula(v) {
  if (v === null || v === undefined) return null;
  if (v instanceof Date || typeof v !== "object") return v;
  if ("result" in v) return valorCelula(v.result); // fórmula
  if ("richText" in v) return v.richText.map((parte) => parte.text).join(""); // texto formatado
  if ("text" in v) return valorCelula(v.text); // hiperlink (o texto pode ser formatado)
  if ("error" in v) return null; // célula com erro (#N/D, #REF! ...)
  return String(v);
}

async function lerXlsx(dados) {
  const planilha = new ExcelJS.Workbook();
  await planilha.xlsx.load(dados);
  const abas = [];
  planilha.eachSheet((aba) => {
    const linhas = [];
    // includeEmpty: true mantém a numeração das linhas igual à do Excel
    // (as mensagens "Linha N" apontam para a linha certa da planilha).
    for (let n = 1; n <= aba.rowCount; n++) {
      const valores = aba.getRow(n).values; // posição 0 vem sempre vazia no exceljs
      const linha = [];
      for (let i = 1; i < valores.length; i++) linha.push(valorCelula(valores[i]));
      linhas.push(linha);
    }
    abas.push([aba.name, linhas]);
  });
  return abas;
}

/** Devolve [[nome_da_aba, [linhas...]]]. Lança ErroImportacao se o formato não serve. */
export async function lerArquivo(nomeArquivo, dados) {
  const nome = (nomeArquivo || "").toLowerCase();
  if (nome.endsWith(".csv")) return lerCsv(dados);
  if (nome.endsWith(".xlsx") || nome.endsWith(".xlsm")) {
    try {
      return await lerXlsx(dados);
    } catch {
      throw new ErroImportacao("Não consegui abrir o arquivo Excel. Ele está corrompido ou protegido por senha?");
    }
  }
  if (nome.endsWith(".xls")) {
    throw new ErroImportacao("O formato antigo .xls não é suportado. Salve a planilha como .xlsx ou .csv.");
  }
  throw new ErroImportacao("Formato não suportado. Envie um arquivo .csv ou .xlsx.");
}

// ---------------------------------------------------------------------
// Preparação dos dados (cabeçalho, detecção de tabela, validação)
// ---------------------------------------------------------------------

/** Procura, nas primeiras linhas, a que mais parece um cabeçalho. */
function acharCabecalho(linhas, chaves, maxBusca = 10) {
  let melhor = null;
  let melhorPontos = 1; // exige pelo menos 2 colunas reconhecidas
  linhas.slice(0, maxBusca).forEach((linha, i) => {
    const nomes = new Set(
      linha.filter((c) => c !== null && c !== undefined && String(c).trim()).map(normalizar),
    );
    const pontos = Math.max(...chaves.map((k) => [...nomes].filter((n) => n in MAPAS[k]).length));
    if (pontos > melhorPontos) {
      melhor = i;
      melhorPontos = pontos;
    }
  });
  return melhor;
}

/** Escolhe a tabela cujo conjunto de colunas mais combina com o cabeçalho. */
function detectarTabela(cabecalho, nomeAba) {
  const nomes = new Set(cabecalho);
  const abaNormalizada = normalizar(nomeAba);
  const placar = [];
  for (const [chave, cfg] of Object.entries(TABELAS)) {
    const reconhecidas = new Set([...nomes].filter((n) => n in MAPAS[chave]).map((n) => MAPAS[chave][n]));
    if (cfg.obrigatorias.some((o) => !reconhecidas.has(o)) || reconhecidas.size < 2) continue;
    const bonus = cfg.dica_aba.some((d) => abaNormalizada.includes(d)) ? 0.5 : 0;
    placar.push([reconhecidas.size + bonus, chave]);
  }
  if (placar.length === 0) return null;
  // Mesma ordenação do Python (maior pontuação primeiro; empate pela chave em ordem decrescente).
  placar.sort((a, b) => b[0] - a[0] || (a[1] < b[1] ? 1 : a[1] > b[1] ? -1 : 0));
  if (placar.length > 1 && placar[0][0] === placar[1][0]) return null; // empate: melhor o usuário escolher
  return placar[0][1];
}

/**
 * Analisa uma aba/arquivo e devolve um "plano" com o que será gravado
 * (ou o motivo de ter sido ignorada).
 */
export function prepararAba(nomeAba, linhas, destino = "auto") {
  const plano = {
    aba: nomeAba,
    chave: null,
    rotulo: null,
    automatico: destino === "auto",
    colunas: [],
    linhas: [],
    lidas: 0,
    erros: [],
    erros_total: 0,
    ignorada: null,
  };

  const chaves = destino === "auto" ? Object.keys(TABELAS) : [destino];
  const idx = acharCabecalho(linhas, chaves);
  if (idx === null) {
    plano.ignorada = "Não encontrei um cabeçalho com colunas conhecidas.";
    return plano;
  }

  const cabecalho = linhas[idx].map((c) => (c !== null && c !== undefined ? normalizar(c) : ""));
  const chave = destino !== "auto" ? destino : detectarTabela(cabecalho, nomeAba);
  if (chave === null) {
    plano.ignorada = "Não consegui descobrir a tabela de destino. Escolha uma manualmente.";
    return plano;
  }

  const cfg = TABELAS[chave];
  const mapa = MAPAS[chave];
  plano.chave = chave;
  plano.rotulo = cfg.rotulo;

  // posição de cada coluna do banco dentro do arquivo (a primeira ocorrência vence)
  const posicao = {};
  cabecalho.forEach((nome, i) => {
    const coluna = mapa[nome];
    if (coluna && !(coluna in posicao)) posicao[coluna] = i;
  });
  const faltando = cfg.obrigatorias.filter((o) => !(o in posicao));
  if (faltando.length) {
    plano.ignorada = `Falta a coluna obrigatória: ${faltando.join(", ")}.`;
    return plano;
  }

  const colunas = cfg.colunas.filter((c) => c in posicao);
  plano.colunas = colunas;

  linhas.slice(idx + 1).forEach((linha, deslocamento) => {
    const numero = idx + 2 + deslocamento; // número da linha como aparece no Excel/CSV
    const valores = colunas.map((c) => (posicao[c] < linha.length ? linha[posicao[c]] : null));
    if (valores.every((v) => valorTexto(v) === null)) return; // linha em branco
    plano.lidas += 1;
    try {
      const registro = colunas.map((c, i) =>
        c in cfg.inteiras ? valorInteiro(valores[i], cfg.inteiras[c]) : valorTexto(valores[i]),
      );
      for (const c of cfg.obrigatorias) {
        if (registro[colunas.indexOf(c)] === null) throw new ErroImportacao(`campo '${c}' vazio`);
      }
      plano.linhas.push(registro);
    } catch (erro) {
      if (!(erro instanceof ErroImportacao)) throw erro;
      plano.erros_total += 1;
      if (plano.erros.length < MAX_ERROS_EXIBIDOS) plano.erros.push(`Linha ${numero}: ${erro.message}`);
    }
  });
  return plano;
}

export async function montarPlanos(nomeArquivo, dados, destino = "auto") {
  const abas = await lerArquivo(nomeArquivo, dados);
  if (destino === "auto" || abas.length === 1) {
    return abas.map(([nome, linhas]) => prepararAba(nome, linhas, destino));
  }

  // Destino escolhido à mão num arquivo com várias abas: importa UMA aba só,
  // a que a detecção automática associa a esse destino (ou a primeira válida).
  const planos = abas.map(([nome, linhas]) => prepararAba(nome, linhas, destino));
  let escolhida = abas.findIndex(([nome, linhas]) => prepararAba(nome, linhas, "auto").chave === destino);
  if (escolhida === -1) escolhida = planos.findIndex((p) => p.chave);
  planos.forEach((plano, i) => {
    if (i !== escolhida && plano.chave) {
      Object.assign(plano, {
        chave: null,
        rotulo: null,
        colunas: [],
        linhas: [],
        lidas: 0,
        erros: [],
        erros_total: 0,
        ignorada: "Outra aba foi usada: com destino manual só uma aba é importada.",
      });
    }
  });
  return planos;
}

// ---------------------------------------------------------------------
// Gravação no banco
// ---------------------------------------------------------------------

/**
 * Grava todos os planos em UMA transação: se algo falhar, nada é salvo.
 * Linhas que violam uma restrição UNIQUE (ex.: mesmo número de linha) são
 * ignoradas e contadas em plano.duplicadas.
 *
 * `cliente` é uma conexão do pool (pool.connect()). Quem chama é responsável
 * por fazer ROLLBACK em caso de erro e por liberar a conexão (release()).
 */
export async function gravar(cliente, planos) {
  await cliente.query("BEGIN");
  for (const plano of planos) {
    plano.inseridas = 0;
    plano.duplicadas = 0;
    if (!plano.chave || plano.linhas.length === 0) continue;
    const tabela = TABELAS[plano.chave].tabela; // nomes vêm só da configuração acima (nunca do arquivo)
    const colunas = plano.colunas.join(", ");
    // Grava em blocos de 500 linhas. Cada valor vira um parâmetro ($1, $2, ...),
    // então nenhum dado do arquivo é colado diretamente no SQL.
    for (let inicio = 0; inicio < plano.linhas.length; inicio += LINHAS_POR_INSERT) {
      const bloco = plano.linhas.slice(inicio, inicio + LINHAS_POR_INSERT);
      const parametros = [];
      const grupos = bloco.map((registro) => {
        const marcadores = registro.map((valor) => {
          parametros.push(valor);
          return `$${parametros.length}`;
        });
        return `(${marcadores.join(", ")})`;
      });
      const comando = `INSERT INTO ${tabela} (${colunas}) VALUES ${grupos.join(", ")} ON CONFLICT DO NOTHING RETURNING 1`;
      const resultado = await cliente.query(comando, parametros);
      plano.inseridas += resultado.rowCount;
    }
    plano.duplicadas = plano.linhas.length - plano.inseridas;
  }
  await cliente.query("COMMIT");
}

/** Texto de um CSV de modelo (só o cabeçalho) para a tabela escolhida. */
export function modeloCsv(chave) {
  return linhaCsv(TABELAS[chave].colunas);
}

// ---------------------------------------------------------------------
// Escrita de CSV (usada no modelo e na exportação do relatório)
// ---------------------------------------------------------------------

/**
 * Monta uma linha de CSV separada por ";" igual ao csv.writer do Python:
 * só coloca aspas quando o valor tem ";", aspas ou quebra de linha,
 * null/undefined viram vazio e a linha termina com \r\n.
 */
export function linhaCsv(valores, separador = ";") {
  return (
    valores
      .map((valor) => {
        if (valor === null || valor === undefined) return "";
        const texto = valor instanceof Date ? valor.toISOString() : String(valor);
        return /[";\r\n]/.test(texto) || texto.includes(separador) ? `"${texto.replace(/"/g, '""')}"` : texto;
      })
      .join(separador) + "\r\n"
  );
}
