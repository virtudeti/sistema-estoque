import csv
import io
import os
import psycopg2
from psycopg2.extras import RealDictCursor
from flask import Flask, abort, render_template, request, redirect, url_for, Response
from dotenv import load_dotenv
from werkzeug.exceptions import RequestEntityTooLarge

import importador

load_dotenv()  # Carrega as variáveis do arquivo .env

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # limite de 5 MB por arquivo importado

DATABASE_URL = os.environ.get("DATABASE_URL")


def get_db_connection():
    """
    Cria e retorna uma conexão ativa com o banco de dados PostgreSQL.
    """
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL não definida. Crie o arquivo .env com a URL completa do banco.")
    conn = psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)
    return conn


@app.route("/")
def index():
    """
    Rota principal do sistema (Dashboard).
    Busca os resumos (KPIs) e as listas das 4 tabelas no PostgreSQL.
    """
    aba_ativa = request.args.get("aba", "tab-equipamentos")
    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("SELECT * FROM equipamentos ORDER BY id ASC;")
    equipamentos = cur.fetchall()

    cur.execute("SELECT * FROM linhas_telefonicas ORDER BY id ASC;")
    linhas = cur.fetchall()

    cur.execute("SELECT * FROM notebooks_desktops ORDER BY id ASC;")
    computadores = cur.fetchall()

    cur.execute("SELECT * FROM impressoras ORDER BY id ASC;")
    impressoras = cur.fetchall()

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
        aba_ativa=aba_ativa,
    )


# ---------------------------------------------------------------------
# EQUIPAMENTOS (Adicionar, Editar, Deletar)
# ---------------------------------------------------------------------
@app.route("/equipamento/adicionar", methods=["POST"])
def adicionar_equipamento():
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

    return redirect(url_for("index", aba="tab-equipamentos"))


@app.route("/equipamento/editar/<int:id>", methods=["POST"])
def editar_equipamento(id):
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
        UPDATE equipamentos
        SET equipamento = %s, modelo = %s, qtd_atual = %s, qtd_entrada = %s, qtd_saida = %s, observacao = %s
        WHERE id = %s;
        """,
        (equipamento, modelo, qtd_atual, qtd_entrada, qtd_saida, observacao, id),
    )
    conn.commit()
    cur.close()
    conn.close()

    return redirect(url_for("index", aba="tab-equipamentos"))


@app.route("/equipamento/deletar/<int:id>", methods=["POST"])
def deletar_equipamento(id):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM equipamentos WHERE id = %s;", (id,))
    conn.commit()
    cur.close()
    conn.close()

    return redirect(url_for("index", aba="tab-equipamentos"))


# ---------------------------------------------------------------------
# LINHAS TELEFÔNICAS (Adicionar, Editar, Deletar)
# ---------------------------------------------------------------------
@app.route("/linha/adicionar", methods=["POST"])
def adicionar_linha():
    linha = request.form.get("linha")
    situacao = request.form.get("situacao")
    tipo_chip = request.form.get("tipo_chip")
    unidade = request.form.get("unidade")
    setor = request.form.get("setor")
    funcao = request.form.get("funcao")
    nome_funcionario = request.form.get("nome_funcionario")

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO linhas_telefonicas (linha, situacao, tipo_chip, unidade, setor, funcao, nome_funcionario)
        VALUES (%s, %s, %s, %s, %s, %s, %s);
        """,
        (linha, situacao, tipo_chip, unidade, setor, funcao, nome_funcionario),
    )
    conn.commit()
    cur.close()
    conn.close()

    return redirect(url_for("index", aba="tab-linhas"))


@app.route("/linha/editar/<int:id>", methods=["POST"])
def editar_linha(id):
    linha = request.form.get("linha")
    situacao = request.form.get("situacao")
    tipo_chip = request.form.get("tipo_chip")
    unidade = request.form.get("unidade")
    setor = request.form.get("setor")
    funcao = request.form.get("funcao")
    nome_funcionario = request.form.get("nome_funcionario")

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        """
        UPDATE linhas_telefonicas
        SET linha = %s, situacao = %s, tipo_chip = %s, unidade = %s, setor = %s, funcao = %s, nome_funcionario = %s
        WHERE id = %s;
        """,
        (linha, situacao, tipo_chip, unidade, setor, funcao, nome_funcionario, id),
    )
    conn.commit()
    cur.close()
    conn.close()

    return redirect(url_for("index", aba="tab-linhas"))


@app.route("/linha/deletar/<int:id>", methods=["POST"])
def deletar_linha(id):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM linhas_telefonicas WHERE id = %s;", (id,))
    conn.commit()
    cur.close()
    conn.close()

    return redirect(url_for("index", aba="tab-linhas"))


# ---------------------------------------------------------------------
# NOTEBOOKS / DESKTOPS (Adicionar, Editar, Deletar)
# ---------------------------------------------------------------------
@app.route("/computador/adicionar", methods=["POST"])
def adicionar_computador():
    setor = request.form.get("setor")
    modelo = request.form.get("modelo")
    memoria = request.form.get("memoria")
    armazenamento = request.form.get("armazenamento")
    processador = request.form.get("processador")
    os_sistema = request.form.get("os")
    nome = request.form.get("nome")
    numero_serie = request.form.get("numero_serie")
    patrimonio = request.form.get("patrimonio")

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO notebooks_desktops
            (setor, modelo, memoria, armazenamento, processador, os, nome, numero_serie, patrimonio)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s);
        """,
        (setor, modelo, memoria, armazenamento, processador, os_sistema, nome, numero_serie, patrimonio),
    )
    conn.commit()
    cur.close()
    conn.close()

    return redirect(url_for("index", aba="tab-computadores"))


@app.route("/computador/editar/<int:id>", methods=["POST"])
def editar_computador(id):
    setor = request.form.get("setor")
    modelo = request.form.get("modelo")
    memoria = request.form.get("memoria")
    armazenamento = request.form.get("armazenamento")
    processador = request.form.get("processador")
    os_sistema = request.form.get("os")
    nome = request.form.get("nome")
    numero_serie = request.form.get("numero_serie")
    patrimonio = request.form.get("patrimonio")

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        """
        UPDATE notebooks_desktops
        SET setor = %s, modelo = %s, memoria = %s, armazenamento = %s,
            processador = %s, os = %s, nome = %s, numero_serie = %s, patrimonio = %s
        WHERE id = %s;
        """,
        (setor, modelo, memoria, armazenamento, processador, os_sistema, nome, numero_serie, patrimonio, id),
    )
    conn.commit()
    cur.close()
    conn.close()

    return redirect(url_for("index", aba="tab-computadores"))


@app.route("/computador/deletar/<int:id>", methods=["POST"])
def deletar_computador(id):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM notebooks_desktops WHERE id = %s;", (id,))
    conn.commit()
    cur.close()
    conn.close()

    return redirect(url_for("index", aba="tab-computadores"))


# ---------------------------------------------------------------------
# IMPRESSORAS (Adicionar, Editar, Deletar)
# ---------------------------------------------------------------------
@app.route("/impressora/adicionar", methods=["POST"])
def adicionar_impressora():
    modelo = request.form.get("modelo")
    local = request.form.get("local")
    ip = request.form.get("ip")
    alugada_unidade = request.form.get("alugada_unidade")
    qt_local = int(request.form.get("qt_local") or 1)
    observacao = request.form.get("observacao")

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO impressoras (modelo, local, ip, alugada_unidade, qt_local, observacao)
        VALUES (%s, %s, %s, %s, %s, %s);
        """,
        (modelo, local, ip, alugada_unidade, qt_local, observacao),
    )
    conn.commit()
    cur.close()
    conn.close()

    return redirect(url_for("index", aba="tab-impressoras"))


@app.route("/impressora/editar/<int:id>", methods=["POST"])
def editar_impressora(id):
    modelo = request.form.get("modelo")
    local = request.form.get("local")
    ip = request.form.get("ip")
    alugada_unidade = request.form.get("alugada_unidade")
    qt_local = int(request.form.get("qt_local") or 1)
    observacao = request.form.get("observacao")

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        """
        UPDATE impressoras
        SET modelo = %s, local = %s, ip = %s, alugada_unidade = %s, qt_local = %s, observacao = %s
        WHERE id = %s;
        """,
        (modelo, local, ip, alugada_unidade, qt_local, observacao, id),
    )
    conn.commit()
    cur.close()
    conn.close()

    return redirect(url_for("index", aba="tab-impressoras"))


@app.route("/impressora/deletar/<int:id>", methods=["POST"])
def deletar_impressora(id):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM impressoras WHERE id = %s;", (id,))
    conn.commit()
    cur.close()
    conn.close()

    return redirect(url_for("index", aba="tab-impressoras"))


# ---------------------------------------------------------------------
# RELATÓRIOS (Todas as 4 abas + Filtro + Exportar CSV)
# ---------------------------------------------------------------------
@app.route("/relatorio")
def relatorio():
    """
    Gera relatórios para impressão / PDF de qualquer uma das 4 categorias:
    equipamentos, linhas, computadores ou impressoras.
    """
    categoria = request.args.get("categoria", "equipamentos")
    filtro = request.args.get("filtro", "todos")

    if categoria not in ("equipamentos", "linhas", "computadores", "impressoras"):
        categoria = "equipamentos"

    conn = get_db_connection()
    cur = conn.cursor()

    if categoria == "equipamentos":
        if filtro == "zerados":
            cur.execute("SELECT * FROM equipamentos WHERE total_real <= 0 ORDER BY id ASC;")
        else:
            cur.execute("SELECT * FROM equipamentos ORDER BY id ASC;")
    elif categoria == "linhas":
        cur.execute("SELECT * FROM linhas_telefonicas ORDER BY id ASC;")
    elif categoria == "computadores":
        cur.execute("SELECT * FROM notebooks_desktops ORDER BY id ASC;")
    elif categoria == "impressoras":
        cur.execute("SELECT * FROM impressoras ORDER BY id ASC;")

    dados = cur.fetchall()
    cur.close()
    conn.close()

    return render_template("relatorio.html", dados=dados, categoria=categoria, filtro=filtro)


@app.route("/relatorio/csv")
def exportar_csv():
    """
    Exporta os dados da categoria escolhida (equipamentos, linhas, computadores, impressoras) em CSV.
    """
    categoria = request.args.get("categoria", "equipamentos")
    if categoria not in ("equipamentos", "linhas", "computadores", "impressoras"):
        categoria = "equipamentos"

    conn = get_db_connection()
    cur = conn.cursor()

    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")

    if categoria == "equipamentos":
        cur.execute("SELECT * FROM equipamentos ORDER BY id ASC;")
        rows = cur.fetchall()
        writer.writerow(["ID", "Equipamento", "Modelo", "Qtd Atual", "Qtd Entrada", "Qtd Saída", "Total Real", "Observação"])
        for r in rows:
            writer.writerow([r["id"], r["equipamento"], r["modelo"], r["qtd_atual"], r["qtd_entrada"], r["qtd_saida"], r["total_real"], r["observacao"]])
        nome_arquivo = "relatorio_equipamentos_ti.csv"

    elif categoria == "linhas":
        cur.execute("SELECT * FROM linhas_telefonicas ORDER BY id ASC;")
        rows = cur.fetchall()
        writer.writerow(["ID", "Linha", "Situação", "Tipo de Chip", "Unidade", "Setor", "Função", "Funcionário"])
        for r in rows:
            writer.writerow([r["id"], r["linha"], r["situacao"], r["tipo_chip"], r["unidade"], r["setor"], r["funcao"], r["nome_funcionario"]])
        nome_arquivo = "relatorio_linhas_telefonicas_ti.csv"

    elif categoria == "computadores":
        cur.execute("SELECT * FROM notebooks_desktops ORDER BY id ASC;")
        rows = cur.fetchall()
        writer.writerow(["ID", "Setor", "Modelo", "Memória", "Armazenamento", "Processador", "OS", "Nome", "Nº de Série", "Patrimônio"])
        for r in rows:
            writer.writerow([r["id"], r["setor"], r["modelo"], r["memoria"], r["armazenamento"], r["processador"], r["os"], r["nome"], r.get("numero_serie"), r.get("patrimonio")])
        nome_arquivo = "relatorio_notebooks_desktops_ti.csv"

    elif categoria == "impressoras":
        cur.execute("SELECT * FROM impressoras ORDER BY id ASC;")
        rows = cur.fetchall()
        writer.writerow(["ID", "Modelo", "Local", "IP", "Alugada / Unidade", "Qt. Local", "Observação"])
        for r in rows:
            writer.writerow([r["id"], r["modelo"], r["local"], r["ip"], r["alugada_unidade"], r["qt_local"], r["observacao"]])
        nome_arquivo = "relatorio_impressoras_ti.csv"

    cur.close()
    conn.close()

    return Response(
        output.getvalue().encode("utf-8-sig"),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment;filename={nome_arquivo}"},
    )


# ---------------------------------------------------------------------
# IMPORTAÇÃO CSV / EXCEL
# ---------------------------------------------------------------------
@app.route("/importar", methods=["GET", "POST"])
def importar():
    contexto = {"tabelas": importador.TABELAS, "resultado": None, "erro": None, "destino": "auto"}
    if request.method == "GET":
        return render_template("importar.html", **contexto)

    arquivo = request.files.get("arquivo")
    destino = request.form.get("destino", "auto")
    contexto["destino"] = destino

    if destino != "auto" and destino not in importador.TABELAS:
        contexto["erro"] = "Destino inválido."
    elif arquivo is None or not arquivo.filename:
        contexto["erro"] = "Selecione um arquivo .csv ou .xlsx."
    else:
        try:
            planos = importador.montar_planos(arquivo.filename, arquivo.read(), destino)
            if any(p["linhas"] for p in planos):
                conn = get_db_connection()
                try:
                    importador.gravar(conn, planos)
                except psycopg2.Error as e:
                    conn.rollback()
                    contexto["erro"] = "O banco recusou os dados (nada foi salvo): " + str(e).strip().splitlines()[0]
                    planos = None
                finally:
                    conn.close()
            else:
                for p in planos:
                    p["inseridas"] = p["duplicadas"] = 0
            contexto["resultado"] = planos
        except ValueError as e:
            contexto["erro"] = str(e)

    return render_template("importar.html", **contexto)


@app.route("/importar/modelo/<chave>.csv")
def modelo_importacao(chave):
    if chave not in importador.TABELAS:
        abort(404)
    return Response(
        importador.modelo_csv(chave).encode("utf-8-sig"),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment;filename=modelo_{chave}.csv"},
    )


@app.errorhandler(RequestEntityTooLarge)
def arquivo_grande(_erro):
    return render_template("importar.html", tabelas=importador.TABELAS, resultado=None,
                           erro="Arquivo maior que 5 MB.", destino="auto"), 413


if __name__ == "__main__":
    app.run(debug=True)
