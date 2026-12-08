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


MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
         "setembro", "outubro", "novembro", "dezembro"]


def data_extenso(carimbo):
    """'07/12/2026 08:00' -> '07 de dezembro de 2026'."""
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})", carimbo or "")
    return f"{m.group(1)} de {MESES[int(m.group(2)) - 1]} de {m.group(3)}" if m else carimbo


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
    if not edicao.get("revisado"):
        det = {}          # extração ainda não revisada não vai para o papel
    return det, edicao


def secao_orgao(i, n, nome, v, d, entrega, slu, e):
    """Seção numerada de um órgão, no formato do modelo: título, número, texto,
    tabela Ações/Serviços x Total, observação e fonte."""
    d = d or {}
    if v:
        q = f'<div class="q"><b>{milhar(v)}</b><span>no total da região</span></div>'
    else:
        q = '<div class="q fora"><b>fora do total</b></div>'
    h = [f'<div class="cab"><span class="k">{i}</span><h2>{e(nome)}</h2>{q}</div>']
    if v and d.get("conta"):
        h.append(f'<p class="num">O número conta: <b>{e(d["conta"])}</b>.</p>')
    if d.get("atuacao"):
        at = d["atuacao"].rstrip(". ") + "."
        h.append(f'<p class="at">{e(at)}</p>')
    topo = "".join(h)
    linhas = [(x["servico"], x.get("quantidade")) for x in d.get("itens") or []]
    if slu:
        linhas = [((f'{b["ra"]} – ' if len(slu) > 1 else "") + s["s"], s["v"]) for b in slu for s in b["servicos"]]
    tab = ""
    if linhas:
        corpo = "".join(f'<tr><td>{e(a)}</td><td class="n">{e(str(q)) if q not in (None, "") else "–"}</td></tr>'
                        for a, q in linhas)
        tab = f'<table><thead><tr><th>Ações / Serviços</th><th>Total</th></tr></thead><tbody>{corpo}</tbody></table>'
    fim = ""
    if d.get("observacao"):
        fim += f'<p class="obs"><b>Observação:</b> {e(d["observacao"])}</p>'
    return f'<div class="org"><div class="topo-s">{topo}</div>{tab}{fim}</div>'


def montar(ra, social, cobertura, tpl, logos, nomes):
    cod, e = ra["cod"], html.escape
    det, edicao = ler_detalhes(cod)

    com = {}
    urls = {}
    for o in social["orgaos"]:
        for it in o["itens"]:
            if it["cod"] == cod and it["atend"] > 0:
                com[o["n"]] = it["atend"]
    total = sum(com.values())
    if total != ra["atend"]:
        sys.exit(f"{cod}: soma dos órgãos ({total}) difere do total da RA ({ra['atend']}).")

    ed = next((x for x in cobertura["editions"] if x["cod"] == cod), None)
    entregas = {}
    for o in (ed["orgaos"] if ed else []):
        entregas.setdefault(o["n"], o)
    slu = [b for b in social.get("slu_ras", []) if b["ed"] == ra["ed"]]

    # todos os órgãos da edição, na ordem do código — a mesma do modelo
    todos = sorted(set(com) | set(entregas), key=ordem_orgao)
    nome = lambda n: nomes.get(n) or sigla(n)
    num_secao = {n: i + 1 for i, n in enumerate(todos)}

    # quadro-resumo: só quem tem número, do maior para o menor
    rank = sorted(com, key=lambda n: (-com[n], ordem_orgao(n)))
    linhas = [f'    <tr><td class="c">{num_secao[n]}</td><td class="o">{e(nome(n))}</td>'
              f'<td class="u">{e((det.get(n) or {}).get("conta") or "")}</td><td class="n">{milhar(com[n])}</td></tr>'
              for n in rank]
    linhas.append(f'    <tr class="tot"><td class="rot" colspan="3">TOTAL DA REGIÃO</td><td class="n">{milhar(total)}</td></tr>')

    frentes = "".join(f'  <div><b>{milhar(com[n])}</b><span>{e((det.get(n) or {}).get("conta") or sigla(n))}'
                      f' ({e(nome(n).split(" – ")[-1])})</span></div>\n' for n in rank[:6])

    secoes = []
    for n in todos:
        e_slu = slu if sigla(n).upper() == "SLU" else None
        secoes.append(secao_orgao(num_secao[n], n, nome(n), com.get(n), det.get(n), entregas.get(n, {}), e_slu, e))

    quando = f', realizada de {e(edicao["periodo"])}' if edicao.get("periodo") else ""
    onde = f' As ações se concentraram na {e(edicao["local"])}.' if edicao.get("local") else ""
    apres = [
        f'Este documento consolida a prestação de contas do programa GDF na sua Porta na Região Administrativa '
        f'de {e(ra["ra"])}, referente à <b>{ra["ed"]}ª edição</b>{quando}.{onde}',
        f'Entregaram relatório <b>{len(todos)} órgãos e entidades</b>. Desses, {len(com)} informaram número de '
        f'atendimentos ou de entregas, que somam <b>{milhar(total)}</b>. Os demais atuaram com serviços de outra '
        f'natureza — limpeza urbana, fiscalização, segurança, obras — ou entregaram relatório sem quantidade.',
        'O relatório traz, primeiro, um quadro-resumo com o número de cada órgão e o que esse número conta. '
        'Em seguida, uma seção por órgão descreve o que foi feito, com os serviços e as quantidades como constam '
        'do relatório que o próprio órgão depositou na pasta oficial de prestação de contas.',
        'Os números são os informados pelos órgãos e não foram auditados. Onde o relatório traz valor aproximado, '
        'unidade diferente de pessoa atendida ou informação a confirmar, a seção do órgão registra uma observação.',
    ]
    top3 = "; ".join(f'{e(nome(n).split(" – ")[-1])}, com {milhar(com[n])}' for n in rank[:3])
    conc = [
        f'Na {ra["ed"]}ª edição do programa, em {e(ra["ra"])}, {len(todos)} órgãos e entidades entregaram relatório '
        f'e {len(com)} informaram quantidade, num total de <b>{milhar(total)} atendimentos e entregas</b>. '
        f'Os três maiores números são: {top3}.',
        'O total reúne unidades diferentes — pessoas atendidas, itens entregues, vagas e cadastros — conforme cada '
        'órgão informou. A leitura de cada número deve considerar o que ele conta e as observações registradas '
        'na seção do órgão.',
    ]
    conc_html = "\n".join(f'<p>{p}</p>' for p in conc)
    apres_html = "\n".join(f'<p class="txt">{p}</p>' for p in apres)

    meta = "<br>".join(x for x in [
        f'<b>Período:</b> {e(edicao["periodo"])}' if edicao.get("periodo") else "",
        f'<b>Local:</b> {e(edicao["local"])}' if edicao.get("local") else ""] if x)
    campos = {
        "__TITULO__": f'Relatório de Gestão — {ra["ra"]} — GDF na sua Porta',
        "__LOGO_PROGRAMA__": logos["programa"], "__LOGO_CABECALHO__": logos["cabecalho"],
        "__EDICAO__": str(ra["ed"]), "__META__": meta,
        "__LOGO_GDF__": logos["gdf"], "__LOGO_GDF_BRANCA__": logos["gdf_branca"],
        "__RA_CLASSE__": "longo" if len(ra["ra"]) > 18 else "",
        "__RA__": e(ra["ra"]), "__DATA_EXTENSO__": data_extenso(social["atualizado"]),
        "__APRESENTACAO__": apres_html, "__CONCLUSAO__": conc_html,
        "__TOTAL__": milhar(total), "__N_PARTICIPANTES__": str(len(todos)), "__N_COM_NUMERO__": str(len(com)),
        "__PANORAMA_FRENTES__": frentes, "__LINHAS_RESUMO__": "\n".join(linhas),
        "__SECOES_ORGAOS__": "\n".join(secoes),
        "__ATUALIZADO__": e(social["atualizado"]),
        "__RA_CSS__": ra["ra"].replace("\\", "").replace('"', ""),
    }
    out = tpl
    for k, v in campos.items():
        out = out.replace(k, v)
    return out, {"total": total, "orgaos": len(com), "participantes": len(todos)}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    manter_html = "--html" in sys.argv
    pedidas = {a.upper() for a in args}

    social, cobertura = ler_snap("index.html"), ler_snap("cobertura.html")
    tpl = open(TEMPLATE, encoding="utf-8").read()
    prog = data_uri("assets/gdf-na-sua-porta.png")
    # marca do programa no cabeçalho corrido: 30 mm de largura, sem perder nitidez
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="113" height="27">'
           f'<image width="113" height="27" xlink:href="{prog}"/></svg>')
    logos = {"programa": prog,
             "cabecalho": "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode(),
             "gdf": data_uri("assets/gdf-horizontal-cor.png"),
             "gdf_branca": data_uri("assets/gdf-horizontal-branca.png")}
    nomes = json.load(open(os.path.join(HERE, "orgaos_nomes.json"), encoding="utf-8"))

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
        doc, res = montar(ra, social, cobertura, tpl, logos, nomes)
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
            esc.add_metadata({"/Title": f'Relatório de Gestão — {ra["ra"]} — GDF na sua Porta',
                              "/Author": AUTOR, "/Subject": "GDF na sua Porta", "/Creator": "", "/Producer": ""})
            with open(base + ".pdf", "wb") as f:
                esc.write(f)
        print(f'{ra["cod"]} {ra["ra"]:<28} {milhar(res["total"]):>8} atend. · {res["orgaos"]:>2} órgãos '
              f'· {len(leitor.pages)} pág.')
    print(f"OK -> {SAIDA}  ({len(ras)} relatórios · dados de {social['atualizado']})")


if __name__ == "__main__":
    main()
