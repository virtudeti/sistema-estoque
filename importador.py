"""
importador.py
Leitura de arquivos CSV / XLSX e gravação no PostgreSQL.

Como funciona:
  1. O arquivo é lido (CSV ou XLSX; no XLSX, cada aba é processada).
  2. O cabeçalho é localizado e os nomes das colunas são "normalizados"
     (sem acento, minúsculas), então "Qtd Saída" vira "qtd_saida".
  3. A tabela de destino é escolhida pelo usuário ou detectada pelas colunas.
  4. Só as colunas reconhecidas são gravadas; o resto é ignorado (ex.: ID, Total Real).

Para aceitar novos nomes de coluna, edite o dicionário TABELAS abaixo.
"""
import csv
import io
import re
import unicodedata
from datetime import date, datetime

# ---------------------------------------------------------------------
# Configuração das tabelas (nomes de colunas iguais aos do banco/templates)
#   tabela       -> nome da tabela no PostgreSQL
#   colunas      -> colunas que podem ser importadas (nesta ordem no modelo)
#   obrigatorias -> linha sem esses campos é ignorada
#   inteiras     -> {coluna: valor usado quando a célula está vazia}
#   apelidos     -> outros nomes de cabeçalho aceitos para cada coluna
#   dica_aba     -> trecho do nome da aba que sugere esta tabela
# ---------------------------------------------------------------------
TABELAS = {
    "equipamentos": {
        "rotulo": "Equipamentos (estoque)",
        "tabela": "equipamentos",
        "colunas": ["equipamento", "modelo", "qtd_atual", "qtd_entrada", "qtd_saida", "observacao"],
        "obrigatorias": ["equipamento"],
        "inteiras": {"qtd_atual": 0, "qtd_entrada": 0, "qtd_saida": 0},
        "apelidos": {
            "equipamento": ["nome_do_equipamento", "item"],
            "qtd_atual": ["quantidade_atual", "atual"],
            "qtd_entrada": ["quantidade_entrada", "entrada"],
            "qtd_saida": ["quantidade_saida", "saida"],
            "observacao": ["obs", "observacoes"],
        },
        "dica_aba": ["equipamento"],
    },
    "linhas": {
        "rotulo": "Linhas telefônicas",
        "tabela": "linhas_telefonicas",
        "colunas": ["linha", "situacao", "tipo_chip", "unidade", "setor", "funcao", "nome_funcionario"],
        "obrigatorias": ["linha"],
        "inteiras": {},
        "apelidos": {
            "linha": ["numero", "telefone", "n_linha"],
            "situacao": ["status"],
            "tipo_chip": ["tipo_de_chip", "chip"],
            "nome_funcionario": ["funcionario", "nome_do_funcionario", "responsavel"],
        },
        "dica_aba": ["linha", "telefon"],
    },
    "computadores": {
        "rotulo": "Notebooks / Desktops",
        "tabela": "notebooks_desktops",
        "colunas": [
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
        "obrigatorias": [],
        "inteiras": {},
        "apelidos": {
            "memoria": ["ram"],
            "armazenamento": ["hd", "ssd", "disco"],
            "os": ["sistema_operacional", "so"],
            "nome": ["nome_maquina", "nome_da_maquina", "hostname"],
            "numero_serie": ["n_de_serie", "no_de_serie", "num_serie", "serie", "serial", "service_tag"],
            "patrimonio": ["n_patrimonio", "no_patrimonio", "tag", "identificacao", "id_equipamento"],
        },
        "dica_aba": ["notebook", "desktop", "computador"],
    },
    "impressoras": {
        "rotulo": "Impressoras",
        "tabela": "impressoras",
        "colunas": ["modelo", "local", "ip", "alugada_unidade", "qt_local", "observacao"],
        "obrigatorias": ["modelo"],
        "inteiras": {"qt_local": 1},
        "apelidos": {
            "alugada_unidade": ["alugada", "tipo"],
            "qt_local": ["qtd_local", "quantidade"],
            "observacao": ["obs", "observacoes"],
        },
        "dica_aba": ["impress"],
    },
}

EXTENSOES = (".csv", ".xlsx", ".xlsm")
MAX_ERROS_EXIBIDOS = 15


# ---------------------------------------------------------------------
# Utilitários
# ---------------------------------------------------------------------
def normalizar(texto):
    """'Qtd Saída' -> 'qtd_saida' (sem acento, minúsculo, separado por _)."""
    texto = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", texto.lower()).strip("_")


def _mapa_apelidos(chave):
    """Devolve {nome_normalizado_do_cabecalho: coluna_do_banco} para uma tabela."""
    cfg = TABELAS[chave]
    mapa = {}
    for coluna in cfg["colunas"]:
        mapa[coluna] = coluna
        for apelido in cfg["apelidos"].get(coluna, []):
            mapa.setdefault(apelido, coluna)
    return mapa


MAPAS = {chave: _mapa_apelidos(chave) for chave in TABELAS}


def valor_texto(v):
    """Converte a célula em texto limpo; vazio e '-' viram None."""
    if v is None:
        return None
    if isinstance(v, (datetime, date)):
        return v.strftime("%d/%m/%Y")
    if isinstance(v, float) and v.is_integer():
        return str(int(v))          # 8199999999.0 -> "8199999999"
    texto = str(v).strip()
    return None if texto in ("", "-") else texto


def valor_inteiro(v, padrao):
    """Converte para inteiro >= 0. Vazio usa o valor padrão."""
    texto = valor_texto(v)
    if texto is None:
        return padrao
    try:
        numero = float(texto.replace(",", "."))
    except ValueError:
        raise ValueError(f"'{texto}' não é um número")
    if not numero.is_integer():
        raise ValueError(f"'{texto}' não é um número inteiro")
    if numero < 0:
        raise ValueError(f"'{texto}' é negativo")
    return int(numero)


# ---------------------------------------------------------------------
# Leitura dos arquivos
# ---------------------------------------------------------------------
def _decodificar(dados):
    for codificacao in ("utf-8-sig", "cp1252"):
        try:
            return dados.decode(codificacao)
        except UnicodeDecodeError:
            continue
    return dados.decode("latin-1")


def _ler_csv(dados):
    texto = _decodificar(dados)
    primeira = texto.split("\n", 1)[0]
    separador = max(";,\t|", key=primeira.count)   # o mais frequente no cabeçalho
    if primeira.count(separador) == 0:
        separador = ";"
    leitor = csv.reader(io.StringIO(texto, newline=""), delimiter=separador)
    return [("CSV", [list(linha) for linha in leitor])]


def _ler_xlsx(dados):
    from openpyxl import load_workbook

    planilha = load_workbook(io.BytesIO(dados), read_only=True, data_only=True)
    abas = []
    try:
        for aba in planilha.worksheets:
            abas.append((aba.title, [list(l) for l in aba.iter_rows(values_only=True)]))
    finally:
        planilha.close()
    return abas


def ler_arquivo(nome_arquivo, dados):
    """Devolve [(nome_da_aba, [linhas...])]. Lança ValueError se o formato não serve."""
    nome = (nome_arquivo or "").lower()
    if nome.endswith(".csv"):
        return _ler_csv(dados)
    if nome.endswith((".xlsx", ".xlsm")):
        try:
            return _ler_xlsx(dados)
        except Exception:
            raise ValueError("Não consegui abrir o arquivo Excel. Ele está corrompido ou protegido por senha?")
    if nome.endswith(".xls"):
        raise ValueError("O formato antigo .xls não é suportado. Salve a planilha como .xlsx ou .csv.")
    raise ValueError("Formato não suportado. Envie um arquivo .csv ou .xlsx.")


# ---------------------------------------------------------------------
# Preparação dos dados (cabeçalho, detecção de tabela, validação)
# ---------------------------------------------------------------------
def _achar_cabecalho(linhas, chaves, max_busca=10):
    """Procura, nas primeiras linhas, a que mais parece um cabeçalho."""
    melhor, melhor_pontos = None, 1          # exige pelo menos 2 colunas reconhecidas
    for i, linha in enumerate(linhas[:max_busca]):
        nomes = {normalizar(c) for c in linha if c is not None and str(c).strip()}
        pontos = max(len(nomes & set(MAPAS[k])) for k in chaves)
        if pontos > melhor_pontos:
            melhor, melhor_pontos = i, pontos
    return melhor


def _detectar_tabela(cabecalho, nome_aba):
    """Escolhe a tabela cujo conjunto de colunas mais combina com o cabeçalho."""
    nomes = set(cabecalho)
    nome_aba = normalizar(nome_aba)
    placar = []
    for chave, cfg in TABELAS.items():
        reconhecidas = {MAPAS[chave][n] for n in nomes if n in MAPAS[chave]}
        if any(o not in reconhecidas for o in cfg["obrigatorias"]) or len(reconhecidas) < 2:
            continue
        bonus = 0.5 if any(d in nome_aba for d in cfg["dica_aba"]) else 0
        placar.append((len(reconhecidas) + bonus, chave))
    if not placar:
        return None
    placar.sort(reverse=True)
    if len(placar) > 1 and placar[0][0] == placar[1][0]:
        return None                              # empate: melhor o usuário escolher
    return placar[0][1]


def preparar_aba(nome_aba, linhas, destino="auto"):
    """
    Analisa uma aba/arquivo e devolve um "plano" com o que será gravado
    (ou o motivo de ter sido ignorada).
    """
    plano = {"aba": nome_aba, "chave": None, "rotulo": None, "automatico": destino == "auto",
             "colunas": [], "linhas": [], "lidas": 0, "erros": [], "erros_total": 0, "ignorada": None}

    chaves = list(TABELAS) if destino == "auto" else [destino]
    idx = _achar_cabecalho(linhas, chaves)
    if idx is None:
        plano["ignorada"] = "Não encontrei um cabeçalho com colunas conhecidas."
        return plano

    cabecalho = [normalizar(c) if c is not None else "" for c in linhas[idx]]
    chave = destino if destino != "auto" else _detectar_tabela(cabecalho, nome_aba)
    if chave is None:
        plano["ignorada"] = "Não consegui descobrir a tabela de destino. Escolha uma manualmente."
        return plano

    cfg, mapa = TABELAS[chave], MAPAS[chave]
    plano["chave"], plano["rotulo"] = chave, cfg["rotulo"]

    # posição de cada coluna do banco dentro do arquivo (a primeira ocorrência vence)
    posicao = {}
    for i, nome in enumerate(cabecalho):
        coluna = mapa.get(nome)
        if coluna and coluna not in posicao:
            posicao[coluna] = i
    faltando = [o for o in cfg["obrigatorias"] if o not in posicao]
    if faltando:
        plano["ignorada"] = f"Falta a coluna obrigatória: {', '.join(faltando)}."
        return plano

    colunas = [c for c in cfg["colunas"] if c in posicao]
    plano["colunas"] = colunas

    for numero, linha in enumerate(linhas[idx + 1:], start=idx + 2):
        valores = {c: (linha[posicao[c]] if posicao[c] < len(linha) else None) for c in colunas}
        if all(valor_texto(v) is None for v in valores.values()):
            continue                              # linha em branco
        plano["lidas"] += 1
        try:
            registro = []
            for c in colunas:
                if c in cfg["inteiras"]:
                    registro.append(valor_inteiro(valores[c], cfg["inteiras"][c]))
                else:
                    registro.append(valor_texto(valores[c]))
            for c in cfg["obrigatorias"]:
                if registro[colunas.index(c)] is None:
                    raise ValueError(f"campo '{c}' vazio")
            plano["linhas"].append(tuple(registro))
        except ValueError as erro:
            plano["erros_total"] += 1
            if len(plano["erros"]) < MAX_ERROS_EXIBIDOS:
                plano["erros"].append(f"Linha {numero}: {erro}")
    return plano


def montar_planos(nome_arquivo, dados, destino="auto"):
    abas = ler_arquivo(nome_arquivo, dados)
    if destino == "auto" or len(abas) == 1:
        return [preparar_aba(nome, linhas, destino) for nome, linhas in abas]

    # Destino escolhido à mão num arquivo com várias abas: importa UMA aba só,
    # a que a detecção automática associa a esse destino (ou a primeira válida).
    planos = [preparar_aba(nome, linhas, destino) for nome, linhas in abas]
    escolhida = next((i for i, (nome, linhas) in enumerate(abas)
                      if preparar_aba(nome, linhas, "auto")["chave"] == destino), None)
    if escolhida is None:
        escolhida = next((i for i, p in enumerate(planos) if p["chave"]), None)
    for i, plano in enumerate(planos):
        if i != escolhida and plano["chave"]:
            plano.update(chave=None, rotulo=None, colunas=[], linhas=[], lidas=0, erros=[], erros_total=0,
                         ignorada="Outra aba foi usada: com destino manual só uma aba é importada.")
    return planos


# ---------------------------------------------------------------------
# Gravação no banco
# ---------------------------------------------------------------------
def gravar(conexao, planos):
    """
    Grava todos os planos em UMA transação: se algo falhar, nada é salvo.
    Linhas que violam uma restrição UNIQUE (ex.: mesmo número de linha) são
    ignoradas e contadas em plano["duplicadas"].
    """
    from psycopg2.extras import execute_values

    with conexao.cursor() as cursor:
        for plano in planos:
            plano["inseridas"] = plano["duplicadas"] = 0
            if not plano["chave"] or not plano["linhas"]:
                continue
            tabela = TABELAS[plano["chave"]]["tabela"]       # nomes vêm só da configuração acima
            colunas = ", ".join(plano["colunas"])
            comando = f"INSERT INTO {tabela} ({colunas}) VALUES %s ON CONFLICT DO NOTHING RETURNING 1"
            inseridas = execute_values(cursor, comando, plano["linhas"], page_size=500, fetch=True)
            plano["inseridas"] = len(inseridas)
            plano["duplicadas"] = len(plano["linhas"]) - len(inseridas)
    conexao.commit()


def modelo_csv(chave):
    """Texto de um CSV de modelo (só o cabeçalho) para a tabela escolhida."""
    saida = io.StringIO()
    csv.writer(saida, delimiter=";").writerow(TABELAS[chave]["colunas"])
    return saida.getvalue()
