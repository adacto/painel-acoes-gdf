#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Gerador dos Relatórios Consolidados por RA — GDF na sua Porta
=============================================================
Um PDF por Região Administrativa, só das RAs que tiveram atendimento, listando
só os órgãos que participaram daquela edição.

Não lê a planilha: reaproveita os retratos que os dois geradores já embutem em
index.html (atendimentos por órgão e quadro da SLU) e cobertura.html (relatórios
entregues por edição). Assim os relatórios batem, número a número, com o painel
publicado. Rode depois de gerar_painel_social.py e gerar_painel_acoes.py.

Uso:
    python3 gerar_relatorios_ra.py            # todas as RAs com atendimento
    python3 gerar_relatorios_ra.py P011 P021  # só as RAs indicadas
    python3 gerar_relatorios_ra.py --html     # guarda também o HTML de cada uma

Saída: relatorios/P0xx_Nome_da_RA.pdf
Requisitos: pypdf e um Chrome/Chromium instalado (variável CHROME aponta outro caminho).
Autoria: Adacto Artur Dornas de Oliveira — SEGOV
"""
import base64, glob, html, json, os, re, shutil, subprocess, sys, tempfile, unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "template_relatorio_ra.html")
SAIDA = os.path.join(HERE, "relatorios")
DETALHES = os.path.join(HERE, "detalhes_ra")
AUTOR = "Adacto Artur Dornas de Oliveira"


def achar_chrome():
    candidatos = [os.environ.get("CHROME"), "/opt/pw-browsers/chromium"]
    candidatos += [shutil.which(n) for n in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable")]
    candidatos += glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome"))
    candidatos += ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                   r"C:\Program Files\Google\Chrome\Application\chrome.exe"]
    for c in candidatos:
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    sys.exit("Não achei o Chrome/Chromium. Informe o caminho na variável CHROME.")


def ler_snap(arquivo):
    h = open(os.path.join(HERE, arquivo), encoding="utf-8").read()
    m = re.search(r"const SNAP\s*=\s*(\{.*?\});\s*\n", h, re.S)
    if not m:
        sys.exit(f"Não achei o retrato (const SNAP) em {arquivo}.")
    return json.loads(m.group(1))


def milhar(n):
    return f"{n:,}".replace(",", ".")


def pct(parte, todo):
    if not todo:
        return "—"
    p = 100 * parte / todo
    if 0 < p < 0.1:
        return "< 0,1%"
    return f"{p:.1f}%".replace(".", ",")


def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_")


def data_uri(caminho):
    with open(os.path.join(HERE, caminho), "rb") as f:
        return "data:image/png;base64," + base64.b64encode(f.read()).decode()


def ordem_orgao(nome):
    m = re.match(r"0*(\d+)", nome)
    return int(m.group(1)) if m else 999


def sigla(nome):
    return re.sub(r"^\d+\s*-\s*", "", nome)


def ler_detalhes(cod):
    """Detalhamento por órgão, extraído dos relatórios e revisado à mão.
    Um JSON por órgão em detalhes_ra/<cod>/NNN.json; _edicao.json traz período e local."""
    pasta = os.path.join(DETALHES, cod)
    det, edicao = {}, {}
    if os.path.isdir(pasta):
        for arq in sorted(glob.glob(os.path.join(pasta, "*.json"))):
            d = json.load(open(arq, encoding="utf-8"))
            if os.path.basename(arq) == "_edicao.json":
                edicao = d
            elif d.get("orgao"):
                det[d["orgao"]] = d
    return det, edicao


def bloco_detalhe(o, d, entrega, e, fora=False):
    """Cartão 'o que o órgão fez'. Só entra o que está no JSON revisado."""
    if not d or not (d.get("atuacao") or d.get("itens")):
        return ""
    qtd = ""
    if not fora:
        qtd = f'<span class="q">{milhar(o["v"])} <small>{e(d.get("conta") or "atendimentos")}</small></span>'
    itens = "".join(
        f'<li><span>{e(i["servico"])}</span>' + (f'<b>{e(str(i["quantidade"]))}</b>' if i.get("quantidade") else "") + "</li>"
        for i in d.get("itens") or [])
    fonte = []
    if entrega.get("arq"):
        fonte.append(f'arquivo “{e(entrega["arq"])}”')
    if entrega.get("data"):
        fonte.append(f'depositado em {e(entrega["data"])}')
    return (f'<div class="det{" fora" if fora else ""}"><div class="det-h"><span class="n">{e(o["n"])}</span>{qtd}</div>'
            + (f'<p class="at">{e(d["atuacao"])}</p>' if d.get("atuacao") else "")
            + (f"<ul>{itens}</ul>" if itens else "")
            + (f'<p class="res"><b>Ressalva:</b> {e(d["ressalva_publica"])}</p>' if d.get("ressalva_publica") else "")
            + (f'<p class="fonte">Fonte: {", ".join(fonte)}.</p>' if fonte else "")
            + "</div>")


def montar(ra, social, cobertura, tpl, logos):
    cod, e = ra["cod"], html.escape
    det, edicao = ler_detalhes(cod)

    # órgãos com número nesta RA, do maior para o menor
    orgs = []
    for o in social["orgaos"]:
        for it in o["itens"]:
            if it["cod"] == cod and it["atend"] > 0:
                orgs.append({"n": o["n"], "v": it["atend"], "url": it.get("url")})
    orgs.sort(key=lambda x: (-x["v"], ordem_orgao(x["n"])))
    total = sum(o["v"] for o in orgs)
    if total != ra["atend"]:
        sys.exit(f"{cod}: soma dos órgãos ({total}) difere do total da RA ({ra['atend']}).")

    ed = next((x for x in cobertura["editions"] if x["cod"] == cod), None)
    entregas = {o["n"]: o for o in (ed["orgaos"] if ed else [])}

    def conta(n):
        return (det.get(n) or {}).get("conta") or ""

    linhas = []
    for i, o in enumerate(orgs):
        nome = e(o["n"])
        if o["url"]:
            nome = f'<a href="{e(o["url"])}">{nome}</a>'
        linhas.append(
            f'      <tr{" class=\"top\"" if i == 0 else ""}><td class="pos">{i + 1}º</td>'
            f'<td class="nome">{nome}</td><td class="conta">{e(conta(o["n"]))}</td>'
            f'<td class="num">{milhar(o["v"])}</td><td class="pct">{pct(o["v"], total)}</td></tr>')
    linhas.append(
        f'      <tr class="total"><td></td><td class="rot" colspan="2">Total da região</td>'
        f'<td class="num">{milhar(total)}</td><td class="pct">100%</td></tr>')

    # capa: as maiores frentes
    frentes = "".join(
        f'<div><span class="n">{e(o["n"])}<span class="c">{e(conta(o["n"]))}</span></span>'
        f'<span class="q">{milhar(o["v"])}</span></div>' for o in orgs[:6])
    frentes_html = f'  <div class="sec">Maiores frentes</div>\n  <div class="frentes">{frentes}</div>'

    # o que cada órgão fez
    cartoes = [bloco_detalhe(o, det.get(o["n"]), entregas.get(o["n"], {}), e) for o in orgs]
    cartoes = [c for c in cartoes if c]
    detalhe_html = ""
    if cartoes:
        detalhe_html = ('<div class="pad quebra">\n  <div class="sec primeira">O que cada órgão fez</div>\n'
                        '  <p class="sec-sub">Serviços e quantidades como constam no relatório de cada órgão. '
                        'Na mesma ordem da tabela.</p>\n  ' + "\n  ".join(cartoes) + "\n</div>")

    # SLU: zeladoria, em unidade física — fora do total
    blocos_slu = [b for b in social.get("slu_ras", []) if b["ed"] == ra["ed"]]
    slu_html = ""
    if blocos_slu:
        partes = []
        for b in blocos_slu:
            titulo = f'<div class="slu-ra">{e(b["ra"])}</div>' if len(blocos_slu) > 1 else ""
            itens = "".join(f'<div><span class="s">{e(s["s"])}</span><span class="v">{e(s["v"])}</span></div>'
                            for s in b["servicos"])
            partes.append(f'<div class="slu-bloco">{titulo}<div class="slu">{itens}</div></div>')
        slu_html = ('  <div class="sec">Zeladoria e limpeza urbana — SLU</div>\n'
                    '  <p class="sec-sub">Serviços medidos em unidade física (toneladas, km, m²). Não entram no total.</p>\n  '
                    + "\n  ".join(partes))

    # demais órgãos com relatório entregue nesta edição, fora do total
    com_numero = {o["n"] for o in orgs}
    area = {x["orgao"]: x["area"] for x in social.get("especial", [])}
    outros, vistos = [], set()
    for n in sorted(entregas, key=ordem_orgao):
        if n in com_numero or n in vistos or (blocos_slu and sigla(n).upper() == "SLU"):
            continue
        vistos.add(n)
        outros.append(n)
    outros_html = ""
    if outros:
        com_det = [bloco_detalhe({"n": n}, det.get(n), entregas[n], e, fora=True) for n in outros]
        lista = [n for n, c in zip(outros, com_det) if not c]
        partes = [c for c in com_det if c]
        if lista:
            itens = "".join(f'<div><span class="n">{e(n)}</span><span class="a">{e(area.get(n, ""))}</span></div>' for n in lista)
            partes.append(f'<div class="outros" style="margin-top:3mm">{itens}</div>')
        outros_html = ('  <div class="sec">Também participaram — fora do total</div>\n'
                       '  <p class="sec-sub">Órgãos com relatório entregue nesta edição, sem número somado ao total: '
                       'entregas de outra natureza ou relatório sem atendimento registrado.</p>\n  ' + "\n  ".join(partes))

    n_part = len(orgs) + len(outros) + (1 if blocos_slu else 0)
    n_fora = n_part - len(orgs)
    sub_part = f"{len(orgs)} com número no total"
    if n_fora:
        sub_part += f" · {n_fora} com relatório entregue, fora do total"
    top = orgs[0]
    quando = f', de {e(edicao["periodo"])}' if edicao.get("periodo") else ""
    lead = (f'A {ra["ed"]}ª edição do GDF na sua Porta{quando}, registrou em {e(ra["ra"])} '
            f'<b>{milhar(total)} atendimentos e entregas</b>, informados por <b>{len(orgs)} órgãos</b>.')
    meta = "Programa GDF na sua Porta"
    if edicao.get("periodo"):
        meta += f'&nbsp;·&nbsp;{e(edicao["periodo"])}'
    if edicao.get("local"):
        meta += f'&nbsp;·&nbsp;{e(edicao["local"])}'

    ress = edicao.get("ressalvas_gerais") or []
    ress_html = ""
    if ress:
        ress_html = ('  <div class="sec">Ressalvas desta edição</div>\n  <ul class="ler">'
                     + "".join(f"<li>{e(r)}</li>" for r in ress) + "</ul>")

    campos = {
        "__TITULO__": f'Relatório consolidado de atendimentos — {ra["ra"]} — GDF na sua Porta',
        "__LOGO_PROGRAMA__": logos["programa"], "__LOGO_GDF__": logos["gdf"],
        "__H1_CLASSE__": "longo" if len(ra["ra"]) > 20 else "",
        "__RA__": e(ra["ra"]), "__EDICAO__": str(ra["ed"]), "__COD__": cod, "__META__": meta,
        "__LEAD__": lead, "__TOTAL__": milhar(total),
        "__N_PARTICIPANTES__": str(n_part), "__PARTICIPANTES_SUB__": sub_part,
        "__TOP_PCT__": pct(top["v"], total),
        "__TOP_SUB__": f'{e(top["n"])} · {milhar(top["v"])}',
        "__BLOCO_FRENTES__": frentes_html,
        "__LINHAS_ORGAOS__": "\n".join(linhas), "__BLOCO_DETALHE__": detalhe_html,
        "__BLOCO_SLU__": slu_html, "__BLOCO_OUTROS__": outros_html, "__BLOCO_RESSALVAS__": ress_html,
        "__ATUALIZADO__": e(social["atualizado"]),
        "__RA_CSS__": ra["ra"].replace("\\", "").replace('"', ""),
    }
    out = tpl
    for k, v in campos.items():
        out = out.replace(k, v)
    return out, {"total": total, "orgaos": len(orgs), "participantes": n_part}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    manter_html = "--html" in sys.argv
    pedidas = {a.upper() for a in args}

    social, cobertura = ler_snap("index.html"), ler_snap("cobertura.html")
    tpl = open(TEMPLATE, encoding="utf-8").read()
    logos = {"programa": data_uri("assets/gdf-na-sua-porta.png"),
             "gdf": data_uri("assets/gdf-horizontal-cor.png")}

    ras = [r for r in social["ras"] if r["atend"] > 0 and (not pedidas or r["cod"] in pedidas)]
    if not ras:
        sys.exit("Nenhuma RA com atendimento para gerar.")

    try:
        from pypdf import PdfReader, PdfWriter
    except ImportError:
        sys.exit("Instale a dependência:  pip install pypdf")
    chrome = achar_chrome()

    os.makedirs(SAIDA, exist_ok=True)
    for ra in ras:
        doc, res = montar(ra, social, cobertura, tpl, logos)
        base = os.path.join(SAIDA, f'{ra["cod"]}_{slug(ra["ra"])}')
        with tempfile.TemporaryDirectory() as tmp:
            fonte = base + ".html" if manter_html else os.path.join(tmp, "relatorio.html")
            open(fonte, "w", encoding="utf-8").write(doc)
            bruto = os.path.join(tmp, "bruto.pdf")
            subprocess.run([chrome, "--headless", "--no-sandbox", "--disable-gpu", "--no-pdf-header-footer",
                            f"--user-data-dir={os.path.join(tmp, 'perfil')}",
                            "--virtual-time-budget=15000", f"--print-to-pdf={bruto}", "file://" + fonte],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)

            # autoria no arquivo, sem rastro da ferramenta que o produziu
            leitor = PdfReader(bruto)
            esc = PdfWriter()
            for pg in leitor.pages:
                esc.add_page(pg)
            esc.add_metadata({"/Title": f'Relatório consolidado de atendimentos — {ra["ra"]}',
                              "/Author": AUTOR, "/Subject": "GDF na sua Porta", "/Creator": "", "/Producer": ""})
            with open(base + ".pdf", "wb") as f:
                esc.write(f)
        print(f'{ra["cod"]} {ra["ra"]:<28} {milhar(res["total"]):>8} atend. · {res["orgaos"]:>2} órgãos '
              f'· {len(leitor.pages)} pág.')
    print(f"OK -> {SAIDA}  ({len(ras)} relatórios · dados de {social['atualizado']})")


if __name__ == "__main__":
    main()
