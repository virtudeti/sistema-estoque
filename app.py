import csv
import io
import os
import psycopg2
from psycopg2.extras import RealDictCursor
from flask import Flask, render_template, request, redirect, url_for, Response
from dotenv import load_dotenv
load_dotenv()  # Carrega as variáveis do arquivo .env



app = Flask(__name__)

# Configuração da conexão com o PostgreSQL.
# Em produção (Render/Railway), defina a variável de ambiente DATABASE_URL.
DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://bd_ti_owner:npg_CFnPHuW7Uc4T@ep-old-dream-b6gpbekj.c-2.sa-east-1.aws.neon.tech/bd_ti?sslmode=require&channel_binding=require"
)


def get_db_connection():
    """
    Cria e retorna uma conexão ativa com o banco de dados PostgreSQL.
    Usa RealDictCursor para que os resultados venham como dicionários (chave: valor),
    facilitando o acesso pelo nome da coluna no HTML.
    """
    conn = psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)
    return conn


@app.route("/")
def index():
    """
    Rota principal do sistema (Dashboard).
    Busca os resumos (KPIs) e as listas das 4 tabelas no PostgreSQL
    para exibir na tela inicial.
    """
    conn = get_db_connection()
    cur = conn.cursor()

    # Busca todos os registros de cada tabela
    cur.execute("SELECT * FROM equipamentos ORDER BY id ASC;")
    equipamentos = cur.fetchall()

    cur.execute("SELECT * FROM linhas_telefonicas ORDER BY id ASC;")
    linhas = cur.fetchall()

    cur.execute("SELECT * FROM notebooks_desktops ORDER BY id ASC;")
    computadores = cur.fetchall()

    cur.execute("SELECT * FROM impressoras ORDER BY id ASC;")
    impressoras = cur.fetchall()

    # Cálculos simples para os cards da Dashboard
    total_itens_estoque = sum(item["total_real"] or 0 for item in equipamentos)
    itens_zerados = sum(1 for item in equipamentos if (item["total_real"] or 0) <= 0)

    resumo = {
        "total_equipamentos": len(equipamentos),
        "total_itens_estoque": total_itens_estoque,
        "itens_zerados": itens_zerados,
        "total_linhas": len(linhas),
        "total_computadores": len(computadores),
        "total_impressoras": len(impressoras),
    }

    cur.close()
    conn.close()

    return render_template(
        "index.html",
        resumo=resumo,
        equipamentos=equipamentos,
        linhas=linhas,
        computadores=computadores,
        impressoras=impressoras,
    )


@app.route("/equipamento/adicionar", methods=["POST"])
def adicionar_equipamento():
    """
    Recebe os dados do formulário HTML via método POST e insere
    um novo equipamento na tabela 'equipamentos' do PostgreSQL.
    """
    equipamento = request.form.get("equipamento")
    modelo = request.form.get("modelo")
    qtd_atual = int(request.form.get("qtd_atual") or 0)
    qtd_entrada = int(request.form.get("qtd_entrada") or 0)
    qtd_saida = int(request.form.get("qtd_saida") or 0)
    observacao = request.form.get("observacao")

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO equipamentos (equipamento, modelo, qtd_atual, qtd_entrada, qtd_saida, observacao)
        VALUES (%s, %s, %s, %s, %s, %s);
        """,
        (equipamento, modelo, qtd_atual, qtd_entrada, qtd_saida, observacao),
    )
    conn.commit()
    cur.close()
    conn.close()

    return redirect(url_for("index"))


@app.route("/equipamento/deletar/<int:id>", methods=["POST"])
def deletar_equipamento(id):
    """
    Remove um equipamento específico do banco de dados com base no ID informado.
    """
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM equipamentos WHERE id = %s;", (id,))
    conn.commit()
    cur.close()
    conn.close()

    return redirect(url_for("index"))


@app.route("/relatorio")
def relatorio():
    """
    Gera uma página de relatório formatada para visualização e impressão (Ctrl+P / Salvar em PDF),
    filtrando opcionalmente por equipamentos com estoque zerado.
    """
    filtro = request.args.get("filtro", "todos")

    conn = get_db_connection()
    cur = conn.cursor()

    if filtro == "zerados":
        cur.execute("SELECT * FROM equipamentos WHERE total_real <= 0 ORDER BY id ASC;")
    else:
        cur.execute("SELECT * FROM equipamentos ORDER BY id ASC;")

    equipamentos = cur.fetchall()
    cur.close()
    conn.close()

    return render_template("relatorio.html", equipamentos=equipamentos, filtro=filtro)


@app.route("/relatorio/csv")
def exportar_csv():
    """
    Exporta os dados da tabela 'equipamentos' em formato CSV
    para download direto e abertura no Excel / Google Sheets.
    """
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM equipamentos ORDER BY id ASC;")
    equipamentos = cur.fetchall()
    cur.close()
    conn.close()

    # Cria o arquivo CSV em memória
    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow(["ID", "Equipamento", "Modelo", "Qtd Atual", "Qtd Entrada", "Qtd Saída", "Total Real", "Observação"])

    for eq in equipamentos:
        writer.writerow([
            eq["id"],
            eq["equipamento"],
            eq["modelo"],
            eq["qtd_atual"],
            eq["qtd_entrada"],
            eq["qtd_saida"],
            eq["total_real"],
            eq["observacao"],
        ])

    return Response(
        output.getvalue().encode("utf-8-sig"),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment;filename=relatorio_equipamentos_ti.csv"},
    )


if __name__ == "__main__":
    # Inicia o servidor local em modo debug para facilitar testes
    app.run(debug=True)
