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


def montar(ra, social, cobertura, tpl, logos):
    cod, e = ra["cod"], html.escape

    # órgãos com atendimento nesta RA, do maior para o menor
    orgs = []
    for o in social["orgaos"]:
        for it in o["itens"]:
            if it["cod"] == cod and it["atend"] > 0:
                orgs.append({"n": o["n"], "v": it["atend"], "url": it.get("url")})
    orgs.sort(key=lambda x: (-x["v"], ordem_orgao(x["n"])))
    total = sum(o["v"] for o in orgs)
    if total != ra["atend"]:
        sys.exit(f"{cod}: soma dos órgãos ({total}) difere do total da RA ({ra['atend']}).")

    # quando o 1º passa do dobro do 2º (caso da SES), ele sai da escala e as
    # barras se medem pelo 2º — senão todas as outras viram um risco
    fora = len(orgs) > 1 and orgs[0]["v"] > 2 * orgs[1]["v"]
    base = orgs[1]["v"] if fora else orgs[0]["v"]
    linhas = []
    for i, o in enumerate(orgs):
        if i == 0 and fora:
            barra = '<span class="fora">maior volume · fora da escala das barras</span>'
        else:
            barra = f'<span class="trk"><i style="width:{max(1.5, 100 * o["v"] / base):.1f}%"></i></span>'
        nome = e(o["n"])
        if o["url"]:
            nome = f'<a href="{e(o["url"])}">{nome}</a>'
        linhas.append(
            f'      <tr{" class=\"top\"" if i == 0 else ""}><td class="pos">{i + 1}º</td>'
            f'<td class="nome">{nome}</td>'
            f'<td class="barra">{barra}</td>'
            f'<td class="num">{milhar(o["v"])}</td><td class="pct">{pct(o["v"], total)}</td></tr>')
    linhas.append(
        f'      <tr class="total"><td></td><td class="rot" colspan="2">Total da região</td>'
        f'<td class="num">{milhar(total)}</td><td class="pct">100%</td></tr>')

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
                    '  <p class="sec-sub">Serviços medidos em unidade física (toneladas, km, m²). Não entram no total de atendimentos.</p>\n  '
                    + "\n  ".join(partes))

    # demais órgãos com relatório entregue nesta edição, sem atendimento no total
    ed = next((x for x in cobertura["editions"] if x["cod"] == cod), None)
    com_numero = {o["n"] for o in orgs}
    area = {x["orgao"]: x["area"] for x in social.get("especial", [])}
    outros = []
    if ed:
        vistos = set()
        for o in sorted(ed["orgaos"], key=lambda x: ordem_orgao(x["n"])):
            n = o["n"]
            if n in com_numero or n in vistos or (blocos_slu and sigla(n).upper() == "SLU"):
                continue
            vistos.add(n)
            outros.append((n, area.get(n, "")))
    outros_html = ""
    if outros:
        itens = "".join(f'<div><span class="n">{e(n)}</span><span class="a">{e(a)}</span></div>' for n, a in outros)
        outros_html = ('  <div class="sec">Também participaram</div>\n'
                       '  <p class="sec-sub">Órgãos com relatório entregue nesta edição, sem número no total de atendimentos '
                       '— em geral por terem entregas de outra natureza (fiscalização, segurança, obras).</p>\n'
                       f'  <div class="outros">{itens}</div>')

    n_part = len(orgs) + len(outros) + (1 if blocos_slu else 0)
    n_fora = n_part - len(orgs)
    sub_part = f"{len(orgs)} com atendimentos medidos"
    if n_fora:
        sub_part += f" · {n_fora} com relatório entregue, fora do total"
    top = orgs[0]
    lead = (f'{e(ra["ra"])} recebeu <b>{milhar(total)} atendimentos</b> de <b>{len(orgs)} órgãos</b> '
            f'na {ra["ed"]}ª edição do GDF na sua Porta.')

    campos = {
        "__TITULO__": f'Relatório consolidado de atendimentos — {ra["ra"]} — GDF na sua Porta',
        "__LOGO_PROGRAMA__": logos["programa"], "__LOGO_GDF__": logos["gdf"],
        "__H1_CLASSE__": "longo" if len(ra["ra"]) > 20 else "",
        "__RA__": e(ra["ra"]), "__EDICAO__": str(ra["ed"]), "__COD__": cod,
        "__LEAD__": lead, "__TOTAL__": milhar(total),
        "__N_PARTICIPANTES__": str(n_part), "__PARTICIPANTES_SUB__": sub_part,
        "__TOP_PCT__": pct(top["v"], total),
        "__TOP_SUB__": f'{e(top["n"])} · {milhar(top["v"])} atendimentos',
        "__LINHAS_ORGAOS__": "\n".join(linhas),
        "__BLOCO_SLU__": slu_html, "__BLOCO_OUTROS__": outros_html,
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
