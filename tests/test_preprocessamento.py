"""Testes unitários e de regressão para retificação de perspectiva em codigo/preprocessamento.py."""
from __future__ import annotations

import os
import re

import cv2
import numpy as np
import pytest

from codigo import preprocessamento as pp


def _area_shoelace(pts: np.ndarray) -> float:
    x = pts[:, 0]
    y = pts[:, 1]
    return 0.5 * abs(sum(float(x[i] * y[(i + 1) % 4] - x[(i + 1) % 4] * y[i]) for i in range(4)))


def _produto_vetorial_sinais(pts: np.ndarray) -> list[float]:
    edges = [pts[(i + 1) % 4] - pts[i] for i in range(4)]
    return [
        float(edges[i][0] * edges[(i + 1) % 4][1] - edges[i][1] * edges[(i + 1) % 4][0])
        for i in range(4)
    ]


def test_ordenar_pontos_45_graus_e_trapezio_assimetrico_sem_colisao():
    # Quadrado rotacionado exatamente a 45 graus (caso clássico de colisão no método antigo)
    diamante = np.array(
        [[100, 300], [300, 100], [500, 300], [300, 500]],
        dtype="float32",
    )
    rng = np.random.default_rng(42)
    for _ in range(10):
        embaralhado = diamante[rng.permutation(4)]
        ord_pts = pp._ordenar_pontos(embaralhado)
        assert ord_pts.shape == (4, 2)
        # 4 vértices distintos
        unicos = {tuple(np.round(p, 2)) for p in ord_pts}
        assert len(unicos) == 4
        # Área preservada e sem auto-interseção (mesmo sinal nos produtos vetoriais)
        assert _area_shoelace(ord_pts) == pytest.approx(80000.0, rel=1e-4)
        sinais = _produto_vetorial_sinais(ord_pts)
        assert all(s > 0 for s in sinais)
        # Índice 0 deve ser o vértice com menor x+y (desempate y -> (300, 100))
        assert tuple(ord_pts[0]) == (300.0, 100.0)

    # Trapézio assimétrico próximo de 45° onde argmin(x+y) e argmin(y-x) colidiam
    trapezio = np.array(
        [[220, 120], [580, 210], [490, 560], [110, 430]],
        dtype="float32",
    )
    ord_trap = pp._ordenar_pontos(trapezio[::-1])
    assert len({tuple(np.round(p, 2)) for p in ord_trap}) == 4
    sinais_trap = _produto_vetorial_sinais(ord_trap)
    assert all(s > 0 for s in sinais_trap)
    assert tuple(ord_trap[0]) == (220.0, 120.0)


def test_validar_quadrilatero_aceita_valido_e_rejeita_degenerados_e_esticados():
    shape = (1000, 800, 3)

    # 1. Válido (documento levemente inclinado em proporção A4)
    valido_quad = np.array(
        [[120, 100], [680, 130], [660, 890], [100, 860]],
        dtype="float32",
    )
    ok, motivo = pp._validar_quadrilatero(valido_quad, img_shape=shape, min_aresta_px=40.0)
    assert ok is True
    assert motivo == "ok"

    # 2. Vértice duplicado / aresta curta
    duplicado = np.array(
        [[120, 100], [120, 100], [660, 890], [100, 860]],
        dtype="float32",
    )
    ok, _ = pp._validar_quadrilatero(duplicado, img_shape=shape, min_aresta_px=40.0)
    assert ok is False

    # 3. Auto-interseção (bowtie / gravata-borboleta)
    bowtie = np.array(
        [[100, 100], [600, 100], [100, 700], [600, 700]],
        dtype="float32",
    )
    ok, motivo = pp._validar_quadrilatero(bowtie, img_shape=shape, min_aresta_px=40.0)
    assert ok is False
    assert "convexo" in motivo or "autointersectante" in motivo

    # 4. Ângulo interno agudo extremo (< 40°) / obtuso (> 140°)
    agudo = np.array(
        [[400, 100], [450, 480], [400, 860], [350, 480]],
        dtype="float32",
    )
    ok, motivo = pp._validar_quadrilatero(agudo, img_shape=shape, min_aresta_px=40.0)
    assert ok is False
    assert "angulo" in motivo

    # 5. Razão entre arestas opostas > 2.2 (trapézio extremo)
    trapezio_extremo = np.array(
        [[300, 100], [460, 100], [740, 700], [60, 700]],
        dtype="float32",
    )
    ok, motivo = pp._validar_quadrilatero(trapezio_extremo, img_shape=shape, min_aresta_px=40.0)
    assert ok is False
    assert "arestas_opostas" in motivo

    # 6. Razão de aspecto extrema (> 3.5 ou < 0.28)
    faixa_alongada = np.array(
        [[50, 400], [750, 400], [750, 520], [50, 520]],
        dtype="float32",
    )
    ok, motivo = pp._validar_quadrilatero(faixa_alongada, img_shape=shape, min_aresta_px=40.0)
    assert ok is False
    assert "razao_aspecto" in motivo

    # 7. Dimensão alvo excessiva (> 2.5x dimensão da imagem)
    gigante = np.array(
        [[0, 0], [2800, 0], [2800, 2200], [0, 2200]],
        dtype="float32",
    )
    ok, motivo = pp._validar_quadrilatero(gigante, img_shape=shape, min_aresta_px=40.0)
    assert ok is False
    assert "dimensao_alvo" in motivo


def test_estrategia_b_assume_quando_estrategia_a_captura_artefato_alongado(monkeypatch):
    # Imagem sintética (1000x1200): fundo escuro (35) e folha clara retangular válida no centro
    bgr = np.full((1000, 1200, 3), 35, dtype=np.uint8)
    cv2.rectangle(bgr, (340, 120), (860, 880), (245, 245, 245), thickness=-1)
    cv2.putText(bgr, "DOCUMENTO FICTICIO", (380, 300), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (20, 20, 20), 2)

    # Forçar Estratégia A (Canny) a devolver apenas uma faixa alongada inválida (> 20% área, razão > 3.5)
    def _canny_artefato(img, t1, t2):
        h, w = img.shape[:2]
        out = np.zeros((h, w), dtype=np.uint8)
        cv2.rectangle(out, (10, int(h * 0.39)), (w - 10, int(h * 0.60)), 255, thickness=2)
        return out

    monkeypatch.setattr(cv2, "Canny", _canny_artefato)

    quad = pp.detectar_documento(bgr)
    assert quad is not None
    ok, motivo = pp._validar_quadrilatero(quad, img_shape=bgr.shape, min_aresta_px=40.0)
    assert ok is True, f"Esperava quad válido vindo da Estratégia B, obteve {motivo}"

    # Verificar que recuperou a folha válida (~520x760) e não a faixa alongada
    tl, tr, br, bl = quad
    largura = max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl))
    altura = max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr))
    assert 480 <= largura <= 580
    assert 700 <= altura <= 820


def test_corrigir_perspectiva_rejeita_quad_invalido_sem_esticar():
    bgr = np.full((900, 700, 3), 240, dtype=np.uint8)
    cv2.putText(bgr, "TEXTO DE TESTE", (150, 450), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (10, 10, 10), 2)

    faixa_invalida = np.array(
        [[20, 350], [680, 350], [680, 480], [20, 480]],
        dtype="float32",
    )
    out = pp.corrigir_perspectiva(bgr, faixa_invalida)
    assert out.shape == bgr.shape
    assert np.array_equal(out, bgr)


def test_preprocessar_para_ocr_registra_rejeicao_sem_salvar_etapa_02(tmp_path, monkeypatch):
    bgr = np.full((900, 700, 3), 245, dtype=np.uint8)
    cv2.putText(bgr, "DOCUMENTO FICTICIO", (100, 400), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (15, 15, 15), 2)
    img_path = tmp_path / "sem_warp.png"
    cv2.imwrite(str(img_path), bgr)

    etapas_dir = tmp_path / "etapas"
    quad_invalido = np.array(
        [[20, 380], [680, 380], [680, 490], [20, 490]],
        dtype="float32",
    )
    monkeypatch.setattr(pp, "detectar_documento", lambda _bgr: quad_invalido)

    res = pp.preprocessar_para_ocr(str(img_path), salvar_etapas_dir=str(etapas_dir))
    info = res["info"]

    assert info["documento_detectado"] is False
    assert "perspectiva_rejeitada_motivo" in info
    assert "razao_aspecto" in info["perspectiva_rejeitada_motivo"]
    assert not (etapas_dir / "sem_warp_02_documento_detectado.jpg").exists()
    assert (etapas_dir / "sem_warp_03_perspectiva.jpg").exists()


def test_retificacao_valida_em_documento_inclinado_preserva_proporcao(tmp_path):
    # Criar folha sintética A4-like (600x840) em perspectiva inclinada dentro de cena 1200x1000
    cena = np.full((1200, 1000, 3), 28, dtype=np.uint8)
    folha_pts = np.array([[210, 160], [770, 210], [820, 1010], [160, 970]], dtype=np.int32)
    cv2.fillPoly(cena, [folha_pts], (246, 246, 246))
    cv2.putText(cena, "CERTIDAO FICTICIA", (270, 340), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (20, 20, 20), 3)
    cv2.putText(cena, "CPF: 529.982.247-25", (270, 440), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (20, 20, 20), 2)

    img_path = tmp_path / "folha_inclinada.png"
    etapas_dir = tmp_path / "etapas_ok"
    cv2.imwrite(str(img_path), cena)

    res = pp.preprocessar_para_ocr(str(img_path), salvar_etapas_dir=str(etapas_dir))
    info = res["info"]

    assert info["documento_detectado"] is True
    assert "perspectiva_rejeitada_motivo" not in info
    assert (etapas_dir / "folha_inclinada_02_documento_detectado.jpg").exists()

    w, h = res["binaria"].size
    proporcao = w / float(h)
    # Folha original tem razão ~600/800 = 0.75; após retificação deve ficar próxima de retrato (~0.55 a 0.95)
    assert 0.55 <= proporcao <= 0.95


def test_fixtures_sinteticas_existem_e_sao_100_por_cento_ficticias():
    fixtures_dir = os.path.join(os.path.dirname(__file__), "fixtures")
    esperados = [
        "cpf_comprovante.txt",
        "rg_identidade.txt",
        "certidao_nascimento.txt",
        "certidao_casamento.txt",
        "certidao_obito.txt",
        "fora_escopo.txt",
    ]
    for nome in esperados:
        caminho = os.path.join(fixtures_dir, nome)
        assert os.path.isfile(caminho), f"Fixture ausente: {caminho}"
        with open(caminho, "r", encoding="utf-8") as f:
            conteudo = f.read()
        assert "DOCUMENTO FICTÍCIO PARA TESTE" in conteudo
        # Garantir que CPFs presentes são válidos por Módulo-11
        for cpf_txt in re.findall(r"\d{3}\.\d{3}\.\d{3}-\d{2}", conteudo):
            digs = [int(c) for c in re.sub(r"\D", "", cpf_txt)]
            assert len(digs) == 11
            s1 = sum(digs[i] * (10 - i) for i in range(9))
            d1 = 0 if (s1 % 11) < 2 else 11 - (s1 % 11)
            s2 = sum(digs[i] * (11 - i) for i in range(10))
            d2 = 0 if (s2 % 11) < 2 else 11 - (s2 % 11)
            assert (digs[9], digs[10]) == (d1, d2), f"CPF inválido na fixture {nome}: {cpf_txt}"
