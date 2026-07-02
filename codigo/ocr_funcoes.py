"""
Funções de processamento OCR e pré-processamento de imagens.

Utiliza:
  - Tesseract OCR para extração de texto
  - OpenCV para pré-processamento
  - Pillow para manipulação de imagens
"""
import pytesseract
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageFilter
import os
import cv2
import numpy as np
from typing import Optional, Tuple, List

from .tesseract_config import apply_to_environment

# Ensure we have consistent TESSDATA_PREFIX and pytesseract settings across modules
apply_to_environment()

def processar_imagem(nome_arquivo: str, imagens_dir: str) -> Optional[str]:
    """
    Processa uma imagem e extrai texto usando OCR.
    
    Args:
        nome_arquivo: Nome do arquivo de imagem
        imagens_dir: Diretório contendo as imagens
        
    Returns:
        Texto extraído ou None se houver erro
    """
    try:
        # Caminho completo da imagem
        caminho_imagem = os.path.join(imagens_dir, nome_arquivo)
        
        # Verificar se arquivo existe
        if not os.path.exists(caminho_imagem):
            print(f"❌ Arquivo não encontrado: {caminho_imagem}")
            return None
        
        # Verificar se arquivo é válido (tamanho > 0)
        if os.path.getsize(caminho_imagem) == 0:
            print(f"❌ Arquivo vazio: {nome_arquivo}")
            return None
        
        print(f"🔄 Processando: {nome_arquivo}")
        
        # Pré-processamento da imagem (retorna PIL.Image)
        imagem_processada = preprocessar_imagem(caminho_imagem)
        
        if imagem_processada is None:
            print(f"❌ Não foi possível processar a imagem: {nome_arquivo}")
            return None

        # Configurações do Tesseract otimizadas para português
        # PSM 3 = segmentação automática (melhor para documentos)
        config = '--oem 3 --psm 3 -l por'

        # Extrair texto (garantir que é PIL.Image)
        texto = pytesseract.image_to_string(imagem_processada, config=config)
        
        print(f"✅ Concluído: {nome_arquivo}")
        return texto.strip()
        
    except (IOError, OSError, ValueError) as e:
        print(f"❌ Erro ao processar {nome_arquivo}: {e}")
        return None

def preprocessar_imagem(caminho_imagem: str) -> Optional[Image.Image]:
    """
    Melhora a qualidade da imagem para melhor OCR.
    
    Aplica as seguintes transformações:
    - Conversão para escala de cinza
    - Autocontraste
    - Filtro de sharpen
    
    Args:
        caminho_imagem: Caminho completo da imagem
        
    Returns:
        Imagem PIL processada ou None se houver erro
    """
    try:
        # Ler imagem com cv2
        imagem = cv2.imread(caminho_imagem)

        # Verificar se a imagem foi carregada
        if imagem is None:
            print(f"⚠️ cv2 não conseguiu ler a imagem, tentando PIL...")
            try:
                pil = Image.open(caminho_imagem)
                # Validar que a imagem é válida
                pil.verify()
                pil = Image.open(caminho_imagem)  # Reabrir após verify
                pil = pil.convert('L')
                pil = ImageOps.autocontrast(pil, cutoff=2)
                pil = pil.filter(ImageFilter.SHARPEN)
                return pil
            except (IOError, OSError, ValueError) as e:
                print(f"⚠️ PIL também falhou: {e}")
                return None

        # Converter para RGB e criar PIL image
        rgb = cv2.cvtColor(imagem, cv2.COLOR_BGR2RGB)
        pil = Image.fromarray(rgb)

        # Converter para escala de cinza, aumentar contraste e aplicar sharpen
        pil = pil.convert('L')
        pil = ImageOps.autocontrast(pil, cutoff=2)
        pil = pil.filter(ImageFilter.SHARPEN)

        return pil
        
    except (IOError, OSError, ValueError, AttributeError) as e:
        print(f"⚠️ Erro fatal no pré-processamento: {e}")
        return None

def criar_imagem_teste() -> bool:
    """
    Cria uma imagem de teste simulando um documento.
    
    Returns:
        True se criado com sucesso, False caso contrário
    """
    try:
        # Definir caminho da imagem (será criada na pasta imagens da raiz)
        project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        imagens_dir = os.path.join(project_root, "imagens")
        os.makedirs(imagens_dir, exist_ok=True)
        # Criar imagem branca (maior para melhor OCR)
        img = Image.new('RGB', (1600, 1000), color='white')
        d = ImageDraw.Draw(img)

        # Tentar usar uma fonte do sistema para melhor legibilidade
        fonte = None
        possiveis_fontes = [r"C:\\Windows\\Fonts\\arial.ttf", r"C:\\Windows\\Fonts\\calibri.ttf", "arial.ttf"]
        for fpath in possiveis_fontes:
            try:
                fonte = ImageFont.truetype(fpath, 36)
                break
            except (IOError, OSError):
                fonte = None
        if fonte is None:
            fonte = ImageFont.load_default()
        
        # Texto de teste (documento fictício)
        texto = """DOCUMENTO DE IDENTIFICACAO
Nome: Maria Oliveira Santos
CPF: 987.654.321-00
RG: 12.345.678-9
Data de Nascimento: 20/07/1985
Orgao Emissor: SSP-MT
Cidade: Barra do Bugres-MT

INFORMACOES DO SISTEMA OCR:
Este eh um documento de teste para validacao
do sistema de reconhecimento optico de caracteres.
Projeto de Estagio em Ciencia da Computacao."""
        
        # Adicionar texto à imagem
        linhas = texto.split('\n')
        y_pos = 40
        # Calcular altura da linha usando textbbox (compatível com PIL 10+)
        bbox = fonte.getbbox("Ay")
        line_height = (bbox[3] - bbox[1]) + 12 if bbox else 48
        for linha in linhas:
            d.text((40, y_pos), linha, fill='black', font=fonte)
            y_pos += line_height
        
        # Salvar imagem em PNG com DPI para melhor qualidade
        caminho_salvar = os.path.join(imagens_dir, "documento_teste.png")
        img.save(caminho_salvar, 'PNG', dpi=(300, 300))
        return True
        
    except (IOError, OSError, ValueError) as e:
        print(f"❌ Erro ao criar imagem teste: {e}")
        return False

def listar_imagens(imagens_dir: str) -> List[str]:
    """
    Lista todas as imagens na pasta 'imagens'.
    
    Args:
        imagens_dir: Diretório com imagens
        
    Returns:
        Lista de nomes de arquivos de imagem
    """
    extensoes = ['.jpg', '.jpeg', '.png', '.bmp', '.tiff']
    imagens = []
    
    try:
        for arquivo in os.listdir(imagens_dir):
            if any(arquivo.lower().endswith(ext) for ext in extensoes):
                imagens.append(arquivo)
    except (IOError, OSError) as e:
        print(f"❌ Erro ao listar imagens: {e}")
    
    return imagens

def extrair_texto_simples(caminho_imagem: str) -> str:
    """
    Versão simples sem pré-processamento (para testes rápidos).
    
    Args:
        caminho_imagem: Caminho completo da imagem
        
    Returns:
        Texto extraído ou mensagem de erro
    """
    try:
        imagem = Image.open(caminho_imagem)
        texto = pytesseract.image_to_string(imagem, lang='por')
        return texto.strip()
    except (IOError, OSError, ValueError) as e:
        return f"Erro: {e}"

def listar_documentos(pasta_caminho: str) -> Tuple[List[str], List[str]]:
    """
    Lista todos os documentos (imagens e PDFs) em uma pasta.
    
    Args:
        pasta_caminho: Caminho da pasta
    
    Returns:
        tuple: (imagens_list, pdfs_list)
    """
    extensoes_imagem = ['.jpg', '.jpeg', '.png', '.bmp', '.tiff']
    extensoes_pdf = ['.pdf']
    imagens = []
    pdfs = []
    
    try:
        if not os.path.isdir(pasta_caminho):
            print(f"❌ Pasta não encontrada: {pasta_caminho}")
            return [], []
        
        for arquivo in os.listdir(pasta_caminho):
            caminho_completo = os.path.join(pasta_caminho, arquivo)
            
            # Pular diretórios
            if os.path.isdir(caminho_completo):
                continue
            
            # Pular arquivos vazios
            if os.path.getsize(caminho_completo) == 0:
                continue
            
            # Verificar extensão
            if any(arquivo.lower().endswith(ext) for ext in extensoes_imagem):
                imagens.append(arquivo)
            elif any(arquivo.lower().endswith(ext) for ext in extensoes_pdf):
                pdfs.append(arquivo)
    
    except (IOError, OSError) as e:
        print(f"❌ Erro ao listar documentos: {e}")
    
    return sorted(imagens), sorted(pdfs)

def processar_pasta(pasta_caminho, resultados_dir, callback_progresso=None):
    """
    Processa todos os documentos (imagens e PDFs) de uma pasta
    
    Args:
        pasta_caminho: caminho da pasta com documentos
        resultados_dir: diretório para salvar resultados
        callback_progresso: function(total, processados, arquivo_atual) para atualizar interface
    
    Returns:
        dict: {
            'sucesso': lista de (arquivo, texto),
            'erro': lista de (arquivo, mensagem_erro),
            'total': total de documentos
        }
    """
    resultados = {
        'sucesso': [],
        'erro': [],
        'total': 0
    }
    
    try:
        # Importar função de PDF aqui para evitar imports circulares
        from .pdf_tools import extract_pdf_text
    except (ImportError, ModuleNotFoundError):
        try:
            from pdf_tools import extract_pdf_text
        except (ImportError, ModuleNotFoundError):
            extract_pdf_text = None
    
    # Listar documentos
    imagens, pdfs = listar_documentos(pasta_caminho)
    total_docs = len(imagens) + len(pdfs)
    resultados['total'] = total_docs
    
    if total_docs == 0:
        print("⚠️ Nenhum documento encontrado na pasta")
        return resultados
    
    processados = 0
    
    # Processar imagens
    for nome_arquivo in imagens:
        try:
            if callback_progresso:
                callback_progresso(total_docs, processados, nome_arquivo)
            
            caminho_completo = os.path.join(pasta_caminho, nome_arquivo)
            print(f"🔄 Processando imagem: {nome_arquivo}")
            
            # Pré-processamento da imagem
            imagem_processada = preprocessar_imagem(caminho_completo)
            
            if imagem_processada is None:
                resultados['erro'].append((nome_arquivo, "Não foi possível processar a imagem"))
                processados += 1
                continue
            
            # Extrair texto
            config = '--oem 3 --psm 3 -l por'
            texto = pytesseract.image_to_string(imagem_processada, config=config)
            
            if texto.strip():
                resultados['sucesso'].append((nome_arquivo, texto.strip()))
                print(f"✅ Imagem concluída: {nome_arquivo}")
            else:
                resultados['erro'].append((nome_arquivo, "Nenhum texto detectado"))
            
            processados += 1
            
        except (IOError, OSError, ValueError) as e:
            resultados['erro'].append((nome_arquivo, str(e)))
            processados += 1
    
    # Processar PDFs
    if extract_pdf_text:
        for nome_arquivo in pdfs:
            try:
                if callback_progresso:
                    callback_progresso(total_docs, processados, nome_arquivo)
                
                caminho_completo = os.path.join(pasta_caminho, nome_arquivo)
                print(f"🔄 Processando PDF: {nome_arquivo}")
                
                texto = extract_pdf_text(caminho_completo)
                
                if texto and texto.strip():
                    resultados['sucesso'].append((nome_arquivo, texto.strip()))
                    print(f"✅ PDF concluído: {nome_arquivo}")
                else:
                    resultados['erro'].append((nome_arquivo, "Nenhum texto extraído do PDF"))
                
                processados += 1
                
            except (IOError, OSError, ValueError) as e:
                resultados['erro'].append((nome_arquivo, str(e)))
                processados += 1
    else:
        print("⚠️ pypdf não disponível, PDFs não serão processados")
        for nome_arquivo in pdfs:
            resultados['erro'].append((nome_arquivo, "pypdf não disponível"))
    
    return resultados