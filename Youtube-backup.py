import streamlit as st
import yt_dlp
import os
import shutil
import tempfile
import re
import zipfile
import io
from urllib.parse import urlparse, parse_qs, urlunparse

st.set_page_config(
    page_title="YouTube Studio & Bulk Backup Pro",
    page_icon="🎬",
    layout="wide"
)

# --- Inicialização de Estados da Sessão ---
if 'queue_urls' not in st.session_state:
    st.session_state.queue_urls = []
if 'processing_results' not in st.session_state:
    st.session_state.processing_results = None
if 'zip_data' not in st.session_state:
    st.session_state.zip_data = None
if 'individual_files' not in st.session_state:
    st.session_state.individual_files = {}

# Verifica disponibilidade do FFmpeg no sistema
FFMPEG_AVAILABLE = shutil.which("ffmpeg") is not None


def sanitize_filename(filename: str) -> str:
    sanitized = re.sub(r'[\\/*?:"<>|]', "", filename)
    return sanitized.strip() if sanitized.strip() else "media_file"


def clean_youtube_url(url: str, force_single_video: bool = False) -> str:
    parsed = urlparse(url)
    qs = parse_qs(parsed.query)
    playlist_id = qs.get('list', [''])[0]
    is_mix = playlist_id.startswith('RD')

    if ('v' in qs) and (force_single_video or is_mix):
        clean_qs = f"v={qs['v'][0]}"
        return urlunparse((parsed.scheme, parsed.netloc, parsed.path, parsed.params, clean_qs, parsed.fragment))
    return url


def create_fresh_cookie_file(cookie_bytes: bytes | None) -> str | None:
    """Cria um arquivo temporário limpo a partir dos bytes originais para evitar corrupção pelo yt-dlp."""
    if not cookie_bytes:
        return None
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".txt")
    tmp.write(cookie_bytes)
    tmp.close()
    return tmp.name


def cleanup_temp_file(filepath: str | None):
    if filepath and os.path.exists(filepath):
        try:
            os.unlink(filepath)
        except Exception:
            pass


def get_common_ydl_opts() -> dict:
    """Opções base com suporte a múltiplos runtimes JS (Deno, Node, Bun, QuickJS) para desafios do YouTube."""
    return {
        'quiet': True,
        'no_warnings': True,
        'nocheckcertificate': True,
        'js_runtimes': {
            'deno': {},
            'node': {},
            'bun': {},
            'quickjs': {},
        },
    }


def expand_urls(input_urls: list, download_full_playlists: bool, cookie_bytes: bytes | None = None) -> list:
    final_urls = []
    cookie_path = create_fresh_cookie_file(cookie_bytes)
    ydl_opts = {
        **get_common_ydl_opts(),
        'extract_flat': True,
        'socket_timeout': 15,
    }
    if cookie_path:
        ydl_opts['cookiefile'] = cookie_path

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            for raw_url in input_urls:
                url = clean_youtube_url(raw_url, force_single_video=not download_full_playlists)
                if ('list=' in url or '/playlist' in url) and download_full_playlists:
                    try:
                        info = ydl.extract_info(url, download=False)
                        if info and 'entries' in info:
                            for entry in info['entries']:
                                if entry and entry.get('url'):
                                    final_urls.append(entry['url'])
                                elif entry and entry.get('id'):
                                    final_urls.append(f"https://www.youtube.com/watch?v={entry['id']}")
                            continue
                    except Exception:
                        pass
                final_urls.append(url)
    finally:
        cleanup_temp_file(cookie_path)

    return final_urls


def search_youtube(query: str, max_results: int = 5, cookie_bytes: bytes | None = None):
    cookie_path = create_fresh_cookie_file(cookie_bytes)
    ydl_opts = {
        **get_common_ydl_opts(),
        'extract_flat': True,
        'skip_download': True,
        'socket_timeout': 10,
    }
    if cookie_path:
        ydl_opts['cookiefile'] = cookie_path

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            res = ydl.extract_info(f"ytsearch{max_results}:{query}", download=False)
            return res.get('entries', []) if res else []
    except Exception:
        return []
    finally:
        cleanup_temp_file(cookie_path)


def download_with_fallback(url: str, base_opts: dict, cookie_bytes: bytes | None, status_callback=None):
    """
    Tenta baixar o vídeo usando estratégias em cascata para contornar os erros:
    - 'Sign in to confirm you’re not a bot'
    - 'Requested format is not available' (quando um player_client retorna apenas storyboards)
    """
    strategies = []

    if cookie_bytes:
        # Estratégia 1: Com Cookies + clientes compatíveis com sessão autenticada (tv, mweb, web_safari, default)
        strategies.append({
            "name": "Cookies + Clientes Híbridos (TV/Web/Mobile)",
            "use_cookies": True,
            "extractor_args": {'youtube': {'player_client': ['tv', 'mweb', 'web_safari', 'default']}},
            "extra_opts": {}
        })
        # Estratégia 2: Com Cookies + cliente padrão sem restrição de formato
        strategies.append({
            "name": "Cookies + Cliente Padrão (Formato Flexível)",
            "use_cookies": True,
            "extractor_args": {},
            "extra_opts": {'format': 'bestaudio/best' if base_opts.get('_is_audio') else 'bv*+ba/b/best'}
        })

    # Estratégia 3: Sem Cookies + clientes Android VR / Web Embedded / iOS (ignora bloqueio de storyboard web)
    strategies.append({
        "name": "Cliente Mobile/VR (Sem Cookies)",
        "use_cookies": False,
        "extractor_args": {'youtube': {'player_client': ['android_vr', 'web_embedded', 'mweb']}},
        "extra_opts": {}
    })

    # Estratégia 4: Fallback universal (qualquer formato disponível sem filtro rígido)
    strategies.append({
        "name": "Fallback Universal (Qualquer Formato Disponível)",
        "use_cookies": bool(cookie_bytes),
        "extractor_args": {'youtube': {'player_client': ['tv', 'android_vr', 'web_embedded', 'web_safari']}},
        "extra_opts": {'format': 'best', 'format_sort': []}
    })

    last_error = None

    for idx, strat in enumerate(strategies, 1):
        cookie_path = create_fresh_cookie_file(cookie_bytes) if strat["use_cookies"] else None
        opts = {k: v for k, v in base_opts.items() if not k.startswith('_')}
        opts.update(get_common_ydl_opts())

        if cookie_path:
            opts['cookiefile'] = cookie_path
        if strat["extractor_args"]:
            opts['extractor_args'] = strat["extractor_args"]
        if strat["extra_opts"]:
            opts.update(strat["extra_opts"])

        if status_callback and idx > 1:
            status_callback(f"Tentativa {idx}/{len(strategies)}: {strat['name']}...")

        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=True)
                if info:
                    return info, strat["name"]
        except Exception as e:
            last_error = e
        finally:
            cleanup_temp_file(cookie_path)

    raise last_error if last_error else RuntimeError("Falha desconhecida ao processar o download.")


# --- Layout da Aplicação ---
st.title("🎬 YouTube Hub & Downloader Pro")

# --- Barra Lateral: Cookies e Diagnóstico ---
cookie_bytes = None
with st.sidebar:
    st.header("🔐 Autenticação & Sistema")

    if FFMPEG_AVAILABLE:
        st.success("✅ FFmpeg detectado (Mesclagem HD e conversão MP3 ativas)")
    else:
        st.warning(
            "⚠️ **FFmpeg não encontrado no PATH!**\n"
            "O app usará streams pré-mesclados para evitar erros. "
            "Para 1080p+ e conversão MP3, instale o FFmpeg no sistema."
        )

    st.markdown(
        "Para evitar bloqueios de bot, exporte seus cookies com a extensão "
        "**Get cookies.txt LOCALLY** (formato Netscape) e envie abaixo:"
    )
    uploaded_cookie_file = st.file_uploader("Enviar arquivo de Cookies (.txt)", type=["txt"])

    if uploaded_cookie_file is not None:
        cookie_bytes = uploaded_cookie_file.getvalue()
        st.success("✅ Cookies carregados na memória (protegidos contra sobrescrita)!")

    with st.expander("🛠️ Dica: Atualizar yt-dlp / EJS"):
        st.caption(
            "O YouTube exige o pacote `yt-dlp-ejs` e um runtime JS (Node.js ou Deno) para "
            "liberar todos os formatos em conexões autenticadas. Execute no terminal:"
        )
        st.code('pip install -U "yt-dlp[default]"', language="bash")

# --- Seção de Pesquisa e Player Integrado ---
with st.expander("🔍 Buscar no YouTube e Assistir", expanded=True):
    col_search, col_btn = st.columns([4, 1])
    with col_search:
        search_query = st.text_input(
            "Buscar vídeo ou canal no YouTube:",
            placeholder="Ex: curso de python completo, música MPB..."
        )
    with col_btn:
        st.write("")
        st.write("")
        do_search = st.button("Buscar", use_container_width=True)

    if do_search and search_query.strip():
        with st.spinner("Buscando no YouTube..."):
            st.session_state.search_results = search_youtube(
                search_query.strip(), max_results=4, cookie_bytes=cookie_bytes
            )

    if 'search_results' in st.session_state and st.session_state.search_results:
        st.markdown("---")
        for item in st.session_state.search_results:
            title = item.get('title', 'Sem título')
            url = item.get('url') or f"https://www.youtube.com/watch?v={item.get('id')}"
            uploader = item.get('uploader', 'Canal desconhecido')

            col_thumb, col_info, col_actions = st.columns([2, 4, 2])
            with col_thumb:
                thumbnails = item.get('thumbnails')
                thumb_url = thumbnails[-1]['url'] if thumbnails else None
                if thumb_url:
                    st.image(thumb_url, use_container_width=True)
            with col_info:
                st.markdown(f"**{title}**")
                st.caption(f"Canal: {uploader}")
                st.caption(f"`{url}`")
            with col_actions:
                if st.button("▶️ Assistir no Player", key=f"play_{item.get('id')}"):
                    st.session_state.current_preview_url = url
                if st.button("➕ Adicionar à Fila", key=f"add_{item.get('id')}"):
                    if url not in st.session_state.queue_urls:
                        st.session_state.queue_urls.append(url)
                        st.toast(f"Adicionado: {title[:30]}...")

    if 'current_preview_url' in st.session_state and st.session_state.current_preview_url:
        st.markdown("### 📺 Player de Vídeo")
        st.video(st.session_state.current_preview_url)

# --- Seção da Fila e Links Diretos ---
st.markdown("---")
st.header("📋 Fila de Download")

col_input, col_queue = st.columns([1, 1])

with col_input:
    direct_urls = st.text_area(
        "Cole links manuais (uma URL por linha):",
        height=140,
        placeholder="https://www.youtube.com/watch?v=...\nhttps://www.youtube.com/playlist?list=..."
    )
    if st.button("➕ Inserir Links da Caixa na Fila"):
        for u in direct_urls.split('\n'):
            cleaned = u.strip()
            if cleaned and cleaned not in st.session_state.queue_urls:
                st.session_state.queue_urls.append(cleaned)
        st.rerun()

with col_queue:
    st.markdown(f"**Itens na Fila ({len(st.session_state.queue_urls)})**")
    if st.session_state.queue_urls:
        for idx, u in enumerate(st.session_state.queue_urls):
            col_u, col_rm = st.columns([5, 1])
            col_u.code(u, language="text")
            if col_rm.button("❌", key=f"del_{idx}"):
                st.session_state.queue_urls.pop(idx)
                st.rerun()
        if st.button("Limpar Toda a Fila"):
            st.session_state.queue_urls = []
            st.rerun()
    else:
        st.info("A fila está vazia. Adicione links via busca ou cole no campo ao lado.")

# --- Configuração do Download ---
with st.form("download_form"):
    st.header("⚙️ Opções de Exportação")
    c1, c2, c3 = st.columns(3)
    with c1:
        download_type = st.radio("Tipo de Arquivo:", ("Vídeo (MP4)", "Apenas Áudio (MP3)"), key="download_type")
        extract_subs = st.checkbox("Incluir Legendas/Letras (.vtt/.srt)")
    with c2:
        video_quality = st.selectbox(
            "Qualidade Preferencial:",
            ("1080", "720", "480", "360"),
            index=0,
            disabled=(download_type != "Vídeo (MP4)"),
            help="Usa ordenação inteligente (format_sort): busca esta resolução ou a mais próxima disponível sem gerar erro."
        )
    with c3:
        playlist_behavior = st.selectbox(
            "Se o link for de Playlist:",
            ("Baixar todos os vídeos da lista", "Baixar apenas o vídeo atual do link"),
            index=0
        )

    start_processing = st.form_submit_button("🚀 Iniciar Download da Fila", use_container_width=True, type="primary")

# --- Processamento ---
if start_processing:
    if not st.session_state.queue_urls:
        st.warning("Adicione pelo menos uma URL à fila antes de iniciar.")
    else:
        st.header("⏳ Processamento em Andamento")
        overall_progress_bar = st.progress(0, text="Validando lista...")
        current_file_label = st.empty()
        current_file_bar = st.progress(0, text="Aguardando...")
        terminal_status_box = st.empty()

        download_full = (playlist_behavior == "Baixar todos os vídeos da lista")
        expanded_urls = expand_urls(
            st.session_state.queue_urls,
            download_full_playlists=download_full,
            cookie_bytes=cookie_bytes
        )

        if not expanded_urls:
            st.error("Nenhum vídeo válido encontrado para processar.")
        else:
            total_items = len(expanded_urls)
            results = []
            individual_files = {}

            def yt_dlp_progress_hook(d):
                if d['status'] == 'downloading':
                    total_bytes = d.get('total_bytes') or d.get('total_bytes_estimate') or 0
                    downloaded_bytes = d.get('downloaded_bytes', 0)
                    if total_bytes > 0:
                        fraction = min(max(downloaded_bytes / total_bytes, 0.0), 1.0)
                        pct_str = f"{fraction * 100:.1f}%"
                        current_file_bar.progress(fraction, text=f"Baixando stream atual: {pct_str}")
                    else:
                        pct_str = "..."
                        current_file_bar.progress(0, text="Baixando stream...")

                    speed = d.get('speed')
                    speed_str = f"{speed / 1024 / 1024:.2f} MiB/s" if speed else "N/A"
                    downloaded_mb = downloaded_bytes / 1024 / 1024
                    total_mb = total_bytes / 1024 / 1024 if total_bytes else 0
                    size_str = f"{downloaded_mb:.1f}MiB de {total_mb:.1f}MiB" if total_bytes else f"{downloaded_mb:.1f}MiB"
                    eta = d.get('eta')
                    eta_str = f"{int(eta) // 60:02d}:{int(eta) % 60:02d}" if eta is not None else "--:--"

                    terminal_status_box.code(
                        f"[download] {pct_str:>6} de ~{size_str} a {speed_str} ETA {eta_str}",
                        language="bash"
                    )
                elif d['status'] == 'finished':
                    current_file_bar.progress(1.0, text="Download concluído! Finalizando arquivo...")
                    terminal_status_box.code("[ pós-processamento ] Finalizando container de mídia...", language="bash")

            with tempfile.TemporaryDirectory() as temp_dir:
                for i, url in enumerate(expanded_urls):
                    overall_pct = i / total_items
                    overall_progress_bar.progress(
                        overall_pct,
                        text=f"Progresso Geral: {i+1} de {total_items} ({(overall_pct * 100):.0f}%)"
                    )
                    result = {"url": url, "status": "Iniciando...", "filename": None, "strategy": None, "error": None}
                    current_file_label.markdown(f"**Processando:** `{url}`")

                    # Cria subpasta isolada por item para capturar com precisão os arquivos gerados
                    item_dir = os.path.join(temp_dir, f"item_{i+1}")
                    os.makedirs(item_dir, exist_ok=True)

                    is_audio = (download_type == "Apenas Áudio (MP3)")
                    base_opts = {
                        '_is_audio': is_audio,
                        'outtmpl': os.path.join(item_dir, '%(title).150B.%(ext)s'),
                        'noplaylist': True,
                        'socket_timeout': 25,
                        'retries': 5,
                        'fragment_retries': 5,
                        'progress_hooks': [yt_dlp_progress_hook],
                        'match_filter': yt_dlp.utils.match_filter_func(
                            '!is_live & live_status != is_upcoming & live_status != is_live'
                        ),
                    }

                    if is_audio:
                        base_opts['format'] = 'ba/b/best'
                        if FFMPEG_AVAILABLE:
                            base_opts['postprocessors'] = [{
                                'key': 'FFmpegExtractAudio',
                                'preferredcodec': 'mp3',
                                'preferredquality': '192',
                            }]
                    else:
                        # Usa format_sort (-S) em vez de filtro restritivo para nunca falhar se a resolução exata não existir
                        if FFMPEG_AVAILABLE:
                            base_opts['format'] = 'bv*+ba/b/best'
                            base_opts['format_sort'] = [f'res:{video_quality}', 'ext:mp4:m4a', 'vcodec:h264']
                            base_opts['merge_output_format'] = 'mp4'
                        else:
                            base_opts['format'] = 'b/best'
                            base_opts['format_sort'] = [f'res:{video_quality}', 'ext:mp4']

                    if extract_subs:
                        base_opts.update({
                            'writesubtitles': True,
                            'writeautomaticsub': True,
                            'subtitleslangs': ['pt.*', 'en.*'],
                            'subtitlesformat': 'srt/vtt/best'
                        })

                    try:
                        down_info, used_strategy = download_with_fallback(
                            url=url,
                            base_opts=base_opts,
                            cookie_bytes=cookie_bytes,
                            status_callback=lambda msg: terminal_status_box.code(f"[fallback] {msg}", language="bash")
                        )

                        # Localiza os arquivos reais salvos na pasta do item
                        saved_files = os.listdir(item_dir)
                        if not saved_files:
                            raise ValueError("Ignorado (live ou nenhum arquivo gerado).")

                        main_file = saved_files[0]
                        for f in saved_files:
                            full_p = os.path.join(item_dir, f)
                            with open(full_p, "rb") as fp:
                                individual_files[f] = fp.read()
                            if f.endswith(('.mp4', '.mp3', '.m4a', '.webm', '.mkv')):
                                main_file = f

                        result["filename"] = main_file
                        result["strategy"] = used_strategy
                        result["status"] = "✅ Concluído!"
                    except Exception as e:
                        err_msg = re.sub(r'\x1b\[[0-9;]*m', '', str(e))
                        result["status"] = "❌ Erro/Ignorado"
                        result["error"] = err_msg

                    results.append(result)

                # Compactação de todos os arquivos gerados em um único ZIP
                overall_progress_bar.progress(0.95, text="Compactando arquivos no ZIP...")
                terminal_status_box.code("[zip] Gerando arquivo final compactado...", language="bash")

                zip_buffer = io.BytesIO()
                with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
                    for fname, fbytes in individual_files.items():
                        zip_file.writestr(fname, fbytes)

                st.session_state.zip_data = zip_buffer.getvalue() if individual_files else None
                st.session_state.individual_files = individual_files
                overall_progress_bar.progress(1.0, text="Finalizado com sucesso!")
                current_file_label.empty()
                current_file_bar.empty()
                terminal_status_box.empty()
                st.session_state.processing_results = results

# --- Exibição de Resultados e Botões de Download ---
if st.session_state.processing_results:
    st.header("📊 Resumo do Processamento")
    with st.expander("Status detalhado de cada item", expanded=True):
        for idx, res in enumerate(st.session_state.processing_results):
            if res['status'] == "✅ Concluído!":
                col_res, col_dl = st.columns([4, 1])
                with col_res:
                    st.success(f"**{res['status']}** `{res['filename']}` *(Modo: {res.get('strategy', 'Padrão')})*")
                with col_dl:
                    fname = res['filename']
                    if fname in st.session_state.get('individual_files', {}):
                        st.download_button(
                            label="⬇️ Baixar",
                            data=st.session_state.individual_files[fname],
                            file_name=fname,
                            key=f"dl_ind_{idx}",
                            use_container_width=True
                        )
            else:
                st.warning(f"**{res['status']}** `{res['url']}` — *Detalhe: {res['error']}*")

if st.session_state.zip_data:
    st.success("Seu pacote completo de backup está pronto para download!")
    st.download_button(
        label="📥 Baixar Todos os Arquivos (ZIP)",
        data=st.session_state.zip_data,
        file_name="backup_youtube.zip",
        mime="application/zip",
        use_container_width=True,
        type="primary"
    )