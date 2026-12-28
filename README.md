# 🎬 YouTube Studio & Bulk Backup Pro

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.25%2B-FF4B4B.svg)](https://streamlit.io/)
[![yt-dlp](https://img.shields.io/badge/yt--dlp-Latest-red.svg)](https://github.com/yt-dlp/yt-dlp)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](#licença)

Uma aplicação Web de alta performance desenvolvida em **Streamlit** e **yt-dlp** para busca, visualização, download individual e backup em lote de vídeos e playlists do YouTube. 

O sistema conta com um **Mecanismo Resiliente de Fallback em Cascata**, contornando bloqueios de bot, restrições de player client e erros de indisponibilidade de formato (como restrições a *storyboards*).


## Aviso de uso

Esta ferramenta destina-se ao backup do seu próprio conteúdo e de conteúdo com licença livre ou com autorização do titular dos direitos. Respeite os Termos de Serviço do YouTube e os direitos autorais aplicáveis. Não utilize esta ferramenta para baixar ou distribuir obras de terceiros sem autorização. O autor não se responsabiliza pelo uso indevido desta ferramenta.

## Capturas de tela

![Busca](print-busca.png)

![Fila de download](print-fila.png)

![Resumo](print-resumo.png)

---

## 📌 Sumário

- [Recursos Principais](#-recursos-principais)
- [Arquitetura & Estratégias de Fallback](#-arquitetura--estratégias-de-fallback)
- [Pré-requisitos de Sistema](#-pré-requisitos-de-sistema)
- [Instalação](#-instalação)
- [Como Executar](#-como-executar)
- [Guia de Uso](#-guia-de-uso)
- [Estrutura de Arquivos Gerados](#-estrutura-de-arquivos-gerados)
- [Solução de Problemas (Troubleshooting)](#-solução-de-problemas-troubleshooting)
- [Isenção de Responsabilidade & Licença](#-isenção-de-responsabilidade--licença)

---

## 🚀 Recursos Principais

- **🔍 Busca Integrada & Player de Preview:** Pesquise vídeos diretamente na interface, assista no player integrado e adicione os resultados à fila de download com um único clique.
- **📋 Gestão de Fila Interativa:** Insira múltiplos links manuais (por linha) ou playlists completas com suporte a remoção individual e exclusão em lote.
- **🔄 Expansão Inteligente de Playlists:** Opção para extrair e baixar todos os vídeos de uma lista de reprodução ou apenas o vídeo referenciado na URL.
- **⚙️ Exportação Personalizada:**
  - **Vídeo (MP4):** Seleção de qualidade preferencial (1080p, 720p, 480p, 360p) via ordenação inteligente (`format_sort`).
  - **Áudio (MP3):** Extração direta com bitrate de 192 kbps (requer FFmpeg).
  - **Legendas/Letras:** Suporte à extração automática em português e inglês nos formatos `.srt` ou `.vtt`.
- **🔐 Autenticação por Cookies:** Suporte a upload de arquivo de cookies (`cookies.txt` no formato Netscape) mantidos em memória temporária isolada para contornar telas de verificação (*"Sign in to confirm you're not a bot"*).
- **📦 Download em Lote (ZIP) & Individual:** Opção para baixar cada arquivo processado separadamente ou extrair um pacote compactado completo (`.zip`).
- **📊 Feedback em Tempo Real:** Terminal visual com métricas de velocidade de download (MiB/s), bytes transferidos, estimativa de tempo restante (ETA) e progresso geral.

---

## 🛡️ Arquitetura & Estratégias de Fallback

O YouTube altera constantemente suas APIs e aplica desafios de código JavaScript (EJS). Para garantir máxima taxa de sucesso nos downloads, esta aplicação aplica uma tentativa em cascata caso o método principal falhe:

```
[Início do Download]
        │
        ├──► 1. Cookies + Clientes Híbridos (tv, mweb, web_safari, default)
        │       └── (Se falhar / sem cookies) ──►
        ├──► 2. Cookies + Cliente Padrão (Formato Flexível)
        │       └── (Se falhar / sem cookies) ──►
        ├──► 3. Cliente Mobile/VR sem Cookies (android_vr, web_embedded, mweb)
        │       └── (Se falhar) ──►
        └──► 4. Fallback Universal (Formato flexível em clientes legados)
```

Essa abordagem contorna a limitação onde clientes padrão retornam apenas *storyboards* (imagens estáticas em grade) em vez das streams de vídeo/áudio reais.

---

## 📋 Pré-requisitos de Sistema

### 1. Dependências Básicas
* **Python**: versão 3.10 ou superior.
* **FFmpeg**: **Altamente recomendado.** Necessário para mesclar streams de vídeo HD (1080p+) com áudio e para conversão de arquivos para MP3.

### 2. Instalação do FFmpeg

- **Linux (Ubuntu/Debian):**
  ```bash
  sudo apt update && sudo apt install ffmpeg -y
  ```
- **macOS (Homebrew):**
  ```bash
  brew install ffmpeg
  ```
- **Windows (Chocolatey / Scoop):**
  ```bash
  choco install ffmpeg
  # ou
  scoop install ffmpeg
  ```

### 3. Runtimes JS (Opcional, mas Recomendado)
O `yt-dlp` pode exigir um runtime JavaScript para solucionar os desafios de assinatura do YouTube. Recomenda-se ter o **Node.js** ou **Deno** instalado no sistema.

---

## 🔧 Instalação

1. **Clone o repositório:**
   ```bash
   git clone https://github.com/rbmeneses/youtube-backup.git
   cd youtube-backup
   ```

2. **Crie e ative um ambiente virtual:**
   ```bash
   # Linux/macOS
   python3 -m venv venv
   source venv/bin/activate

   # Windows
   python -m venv venv
   .\venv\Scripts\activate
   ```

3. **Instale as dependências Python:**
   ```bash
   pip install --upgrade pip
   pip install streamlit "yt-dlp[default]"
   ```

---

## 🖥️ Como Executar

Execute o comando do Streamlit na raiz do projeto:

```bash
streamlit run Youtube-backup.py
```

A aplicação estará acessível no navegador através do endereço: `http://localhost:8501`

---

## 📖 Guia de Uso

### 1. Autenticação (Opcional, para contornar bloqueios)
1. Instale no seu navegador uma extensão de exportação de cookies no formato Netscape (ex: *Get cookies.txt LOCALLY*).
2. Na barra lateral da aplicação, faça o upload do arquivo `.txt` gerado.
3. O status exibirá a confirmação de leitura do cookie.

### 2. Adicionando Conteúdo
- **Via Busca:** Digite um termo na caixa de busca, clique em "Buscar", assista à prévia e clique em **"➕ Adicionar à Fila"**.
- **Via Links Diretos:** Cole uma ou mais URLs no campo de texto (uma por linha) e clique em **"➕ Inserir Links da Caixa na Fila"**.

### 3. Configuração de Download
1. Escolha o **Tipo de Arquivo**: *Vídeo (MP4)* ou *Apenas Áudio (MP3)*.
2. Defina a **Qualidade Preferencial** (1080p, 720p, etc.).
3. Selecione o comportamento para **Playlists** (Baixar tudo ou apenas o vídeo atual).
4. Marque se deseja extrair **Legendas/Letras**.
5. Clique em **"🚀 Iniciar Download da Fila"**.

### 4. Download dos Arquivos
Após o processamento:
- Baixe arquivos de mídia individualmente no painel de resumo.
- Ou clique no botão **"📥 Baixar Todos os Arquivos (ZIP)"** para obter o arquivo compactado contendo todo o lote processado.

---

## 🛠️ Solução de Problemas (Troubleshooting)

### 🔴 "⚠️ FFmpeg não encontrado no PATH!"
- **Causa:** O sistema não localizou o executável do FFmpeg.
- **Impacto:** O app utilizará streams pré-mesclados limitados (geralmente até 720p) e não converterá áudio para MP3 nativamente.
- **Solução:** Instale o FFmpeg e adicione-o às variáveis de ambiente (PATH) do seu SO.

### 🔴 "Sign in to confirm you’re not a bot"
- **Causa:** O YouTube bloqueou a requisição vinda do endereço IP do servidor ou do runtime local.
- **Solução:** Faça o upload de um arquivo `cookies.txt` válido extraído de um navegador logado em uma conta do YouTube.

### 🔴 "Requested format is not available"
- **Causa:** Mudança recente nos clientes internos do player do YouTube.
- **Solução:** O app tentará as estratégias de fallback automaticamente. Caso persista, atualize o `yt-dlp` executando:
  ```bash
  pip install -U "yt-dlp[default]"
  ```

---

## ⚖️ Licença & Isenção de Responsabilidade

Este projeto é disponibilizado sob a licença **MIT**. 

**Isenção de Responsabilidade:** Esta ferramenta foi desenvolvida exclusivamente para fins educacionais e de backup pessoal do próprio conteúdo do usuário. O uso desta aplicação deve estar em conformidade com os Termos de Serviço do YouTube e com as leis de direitos autorais vigentes em sua jurisdição.
