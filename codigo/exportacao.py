"""Exportação estruturada em planilha KIE (CSV Excel-BR) e organização automática de pastas por classe."""
from __future__ import annotations

import csv
import os
import re
import shutil
import sqlite3
import unicodedata
from typing import Any, Dict, List, Optional


def sanitizar_nome_pasta(classe: str) -> str:
    """Converte nome da classe documental em nome seguro de subpasta ASCII."""
    if not classe or not str(classe).strip():
        return "outros"
    nfkd = unicodedata.normalize("NFKD", str(classe).strip().lower())
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    limpo = re.sub(r"[^a-z0-9]+", "_", sem_acento).strip("_")
    return limpo or "outros"


def _resolver_db_path(db_path: Optional[str] = None) -> str:
    if db_path:
        return db_path
    from .config import obter_raiz_projeto
    return os.path.join(obter_raiz_projeto(), ".ocr_documentos.db")


def _buscar_documentos_com_texto(db_path: str) -> List[Dict[str, Any]]:
    from .database import Database

    # Garante que schema mínimo exista caso o banco ainda esteja vazio
    db = Database(db_path=db_path)
    conn = sqlite3.connect(db.db_path, timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT
                d.id,
                d.nome_arquivo,
                d.caminho_arquivo,
                d.tipo,
                d.precisao,
                d.confianca_ocr,
                COALESCE(t.texto, '') AS texto
            FROM documentos d
            LEFT JOIN textos_extraidos t ON d.id = t.documento_id
            ORDER BY d.id ASC
            """
        )
        return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()


def exportar_lote_planilha(caminho_saida: str, db_path: Optional[str] = None) -> Dict[str, Any]:
    """Exporta todo o acervo do SQLite para CSV UTF-8-BOM (delimitador ';') com campos KIE e auditoria."""
    from .document_classifier import obter_macro_categoria
    from .duplicidade import verificar_duplicidade
    from .kie import extrair_campos

    db_resolvido = _resolver_db_path(db_path)
    docs = _buscar_documentos_com_texto(db_resolvido)

    pasta_pai = os.path.dirname(os.path.abspath(caminho_saida))
    if pasta_pai:
        os.makedirs(pasta_pai, exist_ok=True)

    cabecalho = [
        "ID",
        "Arquivo",
        "Classe",
        "Macro_Categoria",
        "Confianca_OCR",
        "Titular_Nome",
        "CPF",
        "CPF_Valido",
        "Nascimento",
        "Emissao",
        "Orgao_Instituicao",
        "CNS_SUS",
        "Naturalidade",
        "Alertas_Auditoria",
        "Status_Duplicidade",
        "Precisa_Revisao",
    ]

    total_linhas = 0
    with open(caminho_saida, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(cabecalho)

        for doc in docs:
            doc_id = int(doc["id"])
            nome = str(doc.get("nome_arquivo") or "")
            tipo = str(doc.get("tipo") or "outros")
            texto = str(doc.get("texto") or "")
            conf_val = float(doc.get("confianca_ocr") or 0.0)
            if conf_val <= 0.0:
                conf_val = float(doc.get("precisao") or 0.0)
            conf_str = f"{conf_val:.1f}%" if conf_val > 0 else "0.0%"

            macro = obter_macro_categoria(tipo)
            res_kie = extrair_campos(
                texto,
                tipo=tipo,
                doc_id=doc_id,
                db_path=db_resolvido,
                usar_llm=False,
            )
            campos = res_kie.campos or {}
            extras = res_kie.extras_civis or {}

            def _val(chave: str) -> str:
                v = (campos.get(chave) or {}).get("valor")
                return "" if v is None else str(v)

            cpf_v_bool = (campos.get("cpf") or {}).get("valido")
            cpf_valido_str = "SIM" if cpf_v_bool is True else ("NAO" if cpf_v_bool is False else "")

            dup = verificar_duplicidade(
                texto=texto,
                nome_arquivo_atual=nome,
                doc_id_atual=doc_id,
                db_path=db_resolvido,
            )
            if dup.get("tem_duplicata_exata"):
                status_dup = "DUPLICADO"
            elif dup.get("tem_vinculo_titular"):
                status_dup = "MESMO_TITULAR"
            else:
                status_dup = "UNICO"

            alertas_str = " | ".join(res_kie.alertas_auditoria or [])
            precisa_rev_str = "SIM" if res_kie.precisa_revisao else "NAO"

            writer.writerow([
                doc_id,
                nome,
                tipo,
                macro,
                conf_str,
                _val("aluno_nome"),
                _val("cpf"),
                cpf_valido_str,
                _val("data_nascimento"),
                _val("data_emissao"),
                _val("instituicao"),
                extras.get("cns_sus", ""),
                extras.get("naturalidade", ""),
                alertas_str,
                status_dup,
                precisa_rev_str,
            ])
            total_linhas += 1

    return {
        "caminho": os.path.abspath(caminho_saida),
        "total_linhas": total_linhas,
    }


def _copiar_sem_sobrescrever_diferente(src: str, dst_dir: str, nome_desejado: Optional[str] = None) -> str:
    nome_final = nome_desejado or os.path.basename(src)
    destino = os.path.join(dst_dir, nome_final)
    shutil.copy2(src, destino)
    return destino


def organizar_por_classe(
    pasta_destino: str,
    db_path: Optional[str] = None,
    pasta_origem_imagens: Optional[str] = None,
    pasta_resultados: Optional[str] = None,
) -> Dict[str, Any]:
    """Copia documentos originais e textos extraídos para subpastas organizadas pela classe detectada.

    Nunca remove arquivos originais.
    """
    db_resolvido = _resolver_db_path(db_path)
    docs = _buscar_documentos_com_texto(db_resolvido)

    os.makedirs(pasta_destino, exist_ok=True)
    pastas_criadas = set()
    docs_organizados = 0
    arquivos_copiados = 0

    for doc in docs:
        nome = str(doc.get("nome_arquivo") or "").strip()
        if not nome:
            continue

        classe = str(doc.get("tipo") or "outros")
        nome_pasta = sanitizar_nome_pasta(classe)
        subpasta = os.path.join(pasta_destino, nome_pasta)
        os.makedirs(subpasta, exist_ok=True)
        pastas_criadas.add(nome_pasta)

        doc_teve_algo = False
        caminho_orig = str(doc.get("caminho_arquivo") or "").strip()
        candidato_orig = None
        if caminho_orig and os.path.isfile(caminho_orig):
            candidato_orig = caminho_orig
        elif pasta_origem_imagens:
            alt = os.path.join(pasta_origem_imagens, nome)
            if os.path.isfile(alt):
                candidato_orig = alt

        if candidato_orig:
            _copiar_sem_sobrescrever_diferente(candidato_orig, subpasta, nome_desejado=os.path.basename(candidato_orig))
            arquivos_copiados += 1
            doc_teve_algo = True

        stem = os.path.splitext(nome)[0]
        nome_txt = f"{stem}_texto.txt"
        txt_copiado = False
        if pasta_resultados:
            candidato_txt = os.path.join(pasta_resultados, nome_txt)
            if os.path.isfile(candidato_txt):
                _copiar_sem_sobrescrever_diferente(candidato_txt, subpasta, nome_desejado=nome_txt)
                arquivos_copiados += 1
                txt_copiado = True
                doc_teve_algo = True

        texto_db = str(doc.get("texto") or "")
        if not txt_copiado and texto_db.strip():
            destino_txt = os.path.join(subpasta, nome_txt)
            with open(destino_txt, "w", encoding="utf-8") as f:
                f.write(texto_db)
            arquivos_copiados += 1
            doc_teve_algo = True

        if doc_teve_algo:
            docs_organizados += 1

    return {
        "pasta_destino": os.path.abspath(pasta_destino),
        "documentos_organizados": docs_organizados,
        "arquivos_copiados": arquivos_copiados,
        "pastas_criadas": sorted(pastas_criadas),
    }
