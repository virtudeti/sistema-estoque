/**
 * banco.mjs
 * ---------------------------------------------------------------------
 * MIGRAÇÃO: substitui a função get_db_connection() do antigo app.py.
 *
 * O banco continua sendo o mesmo PostgreSQL de antes. O endereço vem da
 * variável de ambiente DATABASE_URL (igual ao Python).
 *   - No Netlify: a variável é configurada no painel do projeto
 *     (Variáveis de ambiente). Depois de alterar o valor, faça um novo deploy.
 *   - No computador (netlify dev): pode ficar no arquivo .env da raiz,
 *     que o Netlify CLI carrega sozinho.
 *
 * Diferença em relação ao Python: em vez de abrir e fechar uma conexão a
 * cada requisição, usamos um "pool" (conjunto de conexões reaproveitadas).
 * Isso deixa as páginas mais rápidas e evita abrir conexões demais.
 *
 * MANUTENÇÃO:
 *   - Para consultas simples use `consultar(sql, parametros)`.
 *   - Para várias operações numa mesma transação use `obterConexao()`
 *     e chame `release()` no final (veja a rota /importar em index.mjs).
 *   - Sempre passe valores do usuário como parâmetros ($1, $2, ...),
 *     nunca concatenando texto no SQL (evita SQL injection).
 * ---------------------------------------------------------------------
 */
import pg from "pg";

let pool = null;

/** Cria o pool na primeira vez que for usado e reaproveita nas próximas. */
function obterPool() {
  if (pool) return pool;
  const urlBanco = process.env.DATABASE_URL;
  if (!urlBanco) {
    // Mesma mensagem de erro da versão Python, adaptada ao Netlify.
    throw new Error(
      "DATABASE_URL não definida. Configure a variável de ambiente no Netlify (ou no arquivo .env para uso local) com a URL completa do banco.",
    );
  }
  pool = new pg.Pool({
    connectionString: urlBanco,
    max: 5, // conexões simultâneas por instância do servidor (suficiente para uso interno)
    // O Netlify fecha conexões de saída paradas por 60 s. Fechamos antes
    // disso (30 s) para o pool nunca entregar uma conexão já derrubada.
    idleTimeoutMillis: 30_000,
    connectionTimeoutMillis: 10_000, // desiste de conectar após 10 s (mostra erro em vez de travar)
  });
  // Uma conexão parada que cai (ex.: banco reiniciado) não deve derrubar o servidor.
  pool.on("error", (erro) => console.error("Conexão do banco encerrada inesperadamente:", erro.message));
  return pool;
}

/**
 * Executa um comando SQL e devolve as linhas como objetos
 * (equivale ao cursor RealDictCursor + fetchall() do Python).
 */
export async function consultar(sql, parametros = []) {
  const resultado = await obterPool().query(sql, parametros);
  return resultado.rows;
}

/** Pega uma conexão exclusiva do pool (para transações). Lembre de chamar release(). */
export async function obterConexao() {
  return obterPool().connect();
}

/** Fecha o pool. Usado quando o servidor está sendo desligado. */
export async function fecharBanco() {
  if (pool) await pool.end();
}
