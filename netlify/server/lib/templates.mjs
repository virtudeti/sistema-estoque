/**
 * templates.mjs
 * ---------------------------------------------------------------------
 * MIGRAÇÃO: substitui o render_template() e o url_for() do Flask.
 *
 * Os templates HTML continuam na pasta `templates/` da raiz do projeto.
 * Usamos o Nunjucks, que tem praticamente a mesma sintaxe do Jinja2 usado
 * pelo Flask ({{ variavel }}, {% for %}, {% if %} ...), então os arquivos
 * .html quase não precisaram mudar.
 *
 * MANUTENÇÃO:
 *   - Página nova: crie o .html em `templates/` e chame
 *     `renderizar("arquivo.html", { ...dados })` na rota em index.mjs.
 *   - Rota nova que aparece em links dos templates: adicione o nome dela
 *     em ROTAS abaixo, para o url_for('nome') funcionar no HTML.
 *   - Arquivos CSS/imagens: coloque na pasta `static/` e use
 *     url_for('static', filename='arquivo.css') no HTML.
 * ---------------------------------------------------------------------
 */
import nunjucks from "nunjucks";

/**
 * Nome da rota -> função que monta o endereço.
 * Os nomes são os mesmos das funções do antigo app.py, que é como os
 * templates chamam o url_for (ex.: url_for('deletar_linha', id=l.id)).
 */
const ROTAS = {
  index: () => "/",
  adicionar_equipamento: () => "/equipamento/adicionar",
  deletar_equipamento: ({ id }) => `/equipamento/deletar/${encodeURIComponent(id)}`,
  adicionar_linha: () => "/linha/adicionar",
  deletar_linha: ({ id }) => `/linha/deletar/${encodeURIComponent(id)}`,
  adicionar_computador: () => "/computador/adicionar",
  deletar_computador: ({ id }) => `/computador/deletar/${encodeURIComponent(id)}`,
  adicionar_impressora: () => "/impressora/adicionar",
  deletar_impressora: ({ id }) => `/impressora/deletar/${encodeURIComponent(id)}`,
  relatorio: () => "/relatorio",
  exportar_csv: () => "/relatorio/csv",
  importar: () => "/importar",
  modelo_importacao: ({ chave }) => `/importar/modelo/${encodeURIComponent(chave)}.csv`,
  // Os arquivos da pasta `static/` são publicados na raiz do site pelo
  // Netlify (veja `publish = "static"` no netlify.toml). Por isso
  // static/style.css fica disponível em /style.css.
  static: ({ filename }) => `/${filename}`,
};

// Parâmetros usados para montar o caminho de cada rota (o resto vira ?query=).
const PARAMETROS_DE_CAMINHO = {
  deletar_equipamento: ["id"],
  deletar_linha: ["id"],
  deletar_computador: ["id"],
  deletar_impressora: ["id"],
  modelo_importacao: ["chave"],
  static: ["filename"],
};

/**
 * Versão em JavaScript do url_for do Flask.
 * Parâmetros que não fazem parte do caminho viram query string, igual ao
 * Flask: url_for('relatorio', filtro='zerados') -> /relatorio?filtro=zerados
 */
export function urlFor(nome, argumentos = {}) {
  const montar = ROTAS[nome];
  if (!montar) throw new Error(`url_for: rota desconhecida "${nome}". Adicione-a em ROTAS (templates.mjs).`);
  // O Nunjucks entrega os argumentos nomeados (id=3) num objeto com a marca __keywords.
  const { __keywords, ...parametros } = argumentos ?? {};
  const doCaminho = PARAMETROS_DE_CAMINHO[nome] ?? [];
  const query = new URLSearchParams();
  for (const [chave, valor] of Object.entries(parametros)) {
    if (!doCaminho.includes(chave) && valor !== undefined && valor !== null) query.append(chave, String(valor));
  }
  const textoQuery = query.toString();
  return montar(parametros) + (textoQuery ? `?${textoQuery}` : "");
}

/**
 * Cria a função `renderizar(nomeDoTemplate, dados)`.
 * `pastaTemplates` é o caminho absoluto da pasta `templates/` (calculado em index.mjs).
 */
export function criarRenderizador(pastaTemplates) {
  const ambiente = new nunjucks.Environment(new nunjucks.FileSystemLoader(pastaTemplates), {
    autoescape: true, // igual ao Flask: textos do banco são escapados (protege contra HTML malicioso)
  });
  ambiente.addGlobal("url_for", urlFor);
  return (nomeDoTemplate, dados = {}) => ambiente.render(nomeDoTemplate, dados);
}
