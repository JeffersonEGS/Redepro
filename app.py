"""
Implementação em Flask do sistema de gestão de QR Code para
eletricistas.

Esta aplicação reimplementa em Python (usando o framework Flask) as
funcionalidades do projeto Next.js fornecido.  Ela permite que
usuários façam autenticação, registrem novos colaboradores,
visualizem e editem registros existentes, gerem QR Codes com o link
para a ficha pública do eletricista e façam o download dessas
imagens.  Todos os templates HTML residem no diretório
``templates`` e os arquivos estáticos como CSS, fotos e códigos QR
ficam em ``static``.

Os dados são persistidos em um arquivo JSON (``data.json``) para que
as alterações sobrevivam a reinicializações do servidor.  QR Codes
são gravados em ``static/qr-codes/`` e as fotos enviadas pelos
formularios de cadastro ou edição ficam em ``static/photos/``.  Ao
gerar um QR Code para um novo colaborador a aplicação codifica a URL
pública ``/ficha/<id>``; assim, ao escanear o código sempre serão
mostradas as informações mais recentes do colaborador.

Para executar este sistema instale as dependências listadas em
``requirements.txt`` (Flask e qrcode) e rode ``python app.py``.  O
servidor será iniciado em ``http://127.0.0.1:5000`` por padrão.  Você
pode alterar a chave secreta ou outros parâmetros de configuração no
topo deste arquivo conforme necessário.  Observe que este arquivo
não cria automaticamente os diretórios de dados; portanto, garanta
que ``static/qr-codes`` e ``static/photos`` existam antes de
executar o servidor.
"""

import json
import os
import time
from datetime import datetime
from functools import wraps
from typing import Dict, List, Optional

from flask import (
    Flask,
    flash,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from werkzeug.utils import secure_filename

try:
    import qrcode  # type: ignore
except ImportError:
    qrcode = None  # If qrcode isn't installed the QR functionality will not work

# ---------------------------------------------------------------------------
# Configuração
#
# Ajuste estes caminhos se mover os templates ou arquivos estáticos.  A
# aplicação assume que é executada a partir da raiz do projeto
# ``eletricista_qr_python`` para que caminhos relativos resolvam
# corretamente.  A chave secreta deve ser alterada para um valor
# aleatório em ambiente de produção.
# ---------------------------------------------------------------------------
DATA_FILE = os.path.join(os.path.dirname(__file__), "data.json")
QR_DIR = os.path.join(os.path.dirname(__file__), "static", "qr-codes")
PHOTO_DIR = os.path.join(os.path.dirname(__file__), "static", "photos")
SECRET_KEY = os.environ.get("SECRET_KEY", "replace-me-with-a-random-string")

# Ensure the folders for generated content exist
os.makedirs(QR_DIR, exist_ok=True)
os.makedirs(PHOTO_DIR, exist_ok=True)

app = Flask(__name__)
app.secret_key = SECRET_KEY


def load_data() -> List[Dict]:
    """Carrega a lista de colaboradores a partir do arquivo JSON.

    Retorna uma lista vazia caso o arquivo não exista ou não possa
    ser analisado.  Cada registro de eletricista é um dicionário com
    as chaves definidas no formulário de cadastro.
    """
    if not os.path.exists(DATA_FILE):
        return []
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def save_data(data: List[Dict]) -> None:
    """Persiste a lista de colaboradores de volta para o arquivo JSON."""
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def generate_qr_code(eletricista_id: str) -> str:
    """Gera um arquivo PNG de QR Code para o id fornecido.

    O código gerado codifica a URL da rota ``/ficha/<id>``.  Se o módulo
    ``qrcode`` não estiver disponível a função simplesmente retorna
    uma string vazia.  Caso contrário a imagem é salva no diretório de
    QR Codes e o caminho relativo é retornado para uso nos templates.
    """
    if qrcode is None:
        return ""
    # Constrói a URL absoluta usando o contexto atual da requisição,
    # caso exista; caso contrário utiliza um caminho relativo.
    # ``request.url_root`` termina com uma barra, por isso removemos
    # antes da concatenação.
    try:
        base_url = request.url_root.rstrip("/")
    except RuntimeError:
        # Quando chamado fora de um contexto de requisição (por exemplo via
        # linha de comando) utiliza um endereço padrão.  O QR gerado
        # continuará funcionando uma vez implantado no host configurado.
        base_url = "http://localhost:5000"
    target_url = f"{base_url}{url_for('ficha', eletricista_id=eletricista_id)}"
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(target_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    filename = f"{eletricista_id}.png"
    filepath = os.path.join(QR_DIR, filename)
    img.save(filepath)
    # Retorna o caminho relativo para uso nos templates HTML
    return os.path.join("qr-codes", filename)


def login_required(view_func):
    """Decorator para garantir que o usuário esteja autenticado antes de acessar uma rota."""
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if "user" not in session:
            return redirect(url_for("login"))
        return view_func(*args, **kwargs)

    return wrapped

# ---------------------------------------------------------------------------
# Rotas auxiliares
# ---------------------------------------------------------------------------

@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password() -> str:
    """
    Permite que um colaborador redefina a própria senha informando sua matrícula.

    Se uma matrícula válida for enviada, a senha é redefinida para um valor
    padrão. Em um cenário real, aqui seria enviada uma mensagem por e‑mail ou
    SMS com instruções de recuperação. Como não há integração externa,
    definimos a senha para um valor fixo e exibimos ao usuário.
    """
    if request.method == "POST":
        matricula = request.form.get("matricula", "").strip()
        data = load_data()
        record = next((e for e in data if e.get("matricula") == matricula), None)
        if not record:
            flash("Matrícula não encontrada.")
            return redirect(url_for("forgot_password"))
        # Define uma nova senha padrão. Em produção, gere uma senha
        # aleatória ou envie um link de redefinição.
        new_password = "senha1234"
        record["senha"] = new_password
        save_data(data)
        flash(f"Senha redefinida para {new_password}. Faça login e altere a senha imediatamente.")
        return redirect(url_for("login"))
    # Passa user=None para não mostrar a navegação
    return render_template("forgot_password.html", user=None)


# Página de ajuda
@app.route("/help")
def help_page() -> str:
    """
    Exibe instruções de uso do sistema.

    Esta rota não exige autenticação explícita; quando um usuário está
    logado o menu de navegação é exibido. Se não houver usuário na
    sessão, passa user=None para suprimir o menu.
    """
    user = get_current_user()
    return render_template("help.html", user=user)


def get_current_user() -> Optional[Dict]:
    """Return the currently logged in user from the session."""
    return session.get("user")


def allowed_to_edit(eletricista: Dict) -> Dict[str, bool]:
    """
    Determina quais partes do registro do eletricista o usuário atual
    pode editar.

    Retorna um dicionário booleano para as chaves: ``can_manage``
    (permissão total de CRUD), ``can_edit_dates`` (campos de
    validade) e ``can_edit_self`` (foto e senha).  Estas permissões
    correspondem às regras do sistema original:

    * coordenação: possui todas as permissões
    * supervisor, técnico: podem editar datas de todos os eletricistas
    * eletricista: pode editar apenas sua própria foto e senha
    """
    user = get_current_user()
    if not user:
        return {"can_manage": False, "can_edit_dates": False, "can_edit_self": False}
    if user["type"] == "coordenacao":
        return {"can_manage": True, "can_edit_dates": True, "can_edit_self": True}
    if user["type"] in ("supervisor", "tecnico"):
        return {
            "can_manage": False,
            "can_edit_dates": True,
            "can_edit_self": user["id"] == eletricista["id"],
        }
    # eletricista
    return {
        "can_manage": False,
        "can_edit_dates": False,
        "can_edit_self": user["id"] == eletricista["id"],
    }


def can_sign_employee(eletricista: Dict) -> bool:
    """Retorna ``True`` se o usuário atual puder assinar como empregado."""
    user = get_current_user()
    return user is not None and user["type"] == "eletricista" and user["id"] == eletricista.get("id")


def can_sign_responsible(eletricista: Dict) -> bool:
    """Retorna ``True`` se o usuário atual puder assinar como responsável técnico."""
    user = get_current_user()
    # Only coordination can sign as responsible
    return user is not None and user["type"] == "coordenacao"


def is_expiring_soon(date_str: str) -> bool:
    """
    Verifica se uma data está a menos de três meses do vencimento.

    A função aceita os formatos ``MM/AA`` e ``DD/MM/AAAA``.  Para
    cadeias com dois componentes (``MM/AA``) o dia é considerado o
    primeiro do mês.  Para cadeias com três componentes
    (``DD/MM/AAAA``) utiliza‑se o dia indicado.  Se o ano possui
    apenas dois dígitos ele é interpretado como 20xx.  Retorna
    ``False`` se a data não puder ser interpretada.
    """
    if not date_str:
        return False
    parts = date_str.split("/")
    try:
        if len(parts) == 2:
            # Format MM/AA
            month_str, year_str = parts
            day = 1
            month = int(month_str)
            # Interpret two‑digit years as 20xx
            if len(year_str) == 2:
                year = 2000 + int(year_str)
            else:
                year = int(year_str)
        elif len(parts) == 3:
            # Format DD/MM/AAAA
            day_str, month_str, year_str = parts
            day = int(day_str)
            month = int(month_str)
            if len(year_str) == 2:
                year = 2000 + int(year_str)
            else:
                year = int(year_str)
        else:
            return False
        # Build expiry date as first day of the month following the
        # provided month to ensure the entire month counts as valid.
        # For example, a validity of 31/12/2025 is considered valid
        # until the end of December 2025.
        # Compute the first day of the next month
        if month == 12:
            expiry_date = datetime(year + 1, 1, 1)
        else:
            expiry_date = datetime(year, month + 1, 1)
        # Compute three months from now
        now = datetime.now()
        three_months = datetime(now.year, now.month, 1)
        for _ in range(3):
            if three_months.month == 12:
                three_months = datetime(three_months.year + 1, 1, 1)
            else:
                three_months = datetime(three_months.year, three_months.month + 1, 1)
        return expiry_date <= three_months
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@app.route("/", methods=["GET", "POST"])
def login() -> str:
    """
    Exibe o formulário de login e autentica usuários.

    O usuário informa uma ``matricula`` e uma ``senha``.  Se as
    credenciais coincidirem com a conta administrativa (matrícula
    ``admin`` e senha ``admin123``) o usuário é autenticado com o
    papel de coordenação.  Caso contrário, as credenciais são
    comparadas com os colaboradores cadastrados; em caso de acerto o
    usuário recebe o papel correspondente (``eletricista``,
    ``supervisor`` ou ``tecnico``).  Credenciais inválidas geram uma
    mensagem de erro.
    """
    if "user" in session:
        return redirect(url_for("dashboard"))
    error = None
    if request.method == "POST":
        matricula = request.form.get("matricula", "").strip()
        senha = request.form.get("senha", "").strip()
        # Admin login
        if matricula == "admin" and senha == "admin123":
            session["user"] = {
                "id": "coord-1",
                "type": "coordenacao",
                "nome": "Coordenação",
                "matricula": "admin",
            }
            return redirect(url_for("dashboard"))
        data = load_data()
        user = next(
            (e for e in data if e.get("matricula") == matricula and e.get("senha") == senha),
            None,
        )
        if user:
            session["user"] = {
                "id": user["id"],
                "type": user.get("tipo", "eletricista"),
                "nome": user["nome"],
                "matricula": user["matricula"],
            }
            return redirect(url_for("dashboard"))
        error = "Credenciais inválidas. Tente novamente."
    return render_template("login.html", error=error)


@app.route("/logout")
def logout() -> str:
    """Limpa a sessão atual e retorna para a página de login."""
    session.pop("user", None)
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required
def dashboard() -> str:
    """
    Página inicial para usuários autenticados.

    O painel adapta seu conteúdo com base no papel do usuário:

    * Para usuários do tipo ``eletricista`` ele carrega o próprio
      registro e o exibe no mesmo estilo da visualização detalhada.
    * Para qualquer outro papel (coordenação, supervisor, técnico) ele
      apresenta as mesmas informações disponíveis na lista de
      colaboradores, incluindo pesquisa e notificações de vencimento.
      Assim a página "Início" sempre contém dados úteis em vez de uma
      mensagem de boas‑vindas simples.
    """
    user = get_current_user()
    # When the logged in user is an electrician, show only their own
    # details in the profile layout.  We reuse the profile logic from
    # ``view.html`` by providing the same context variables.
    if user["type"] == "eletricista":
        data = load_data()
        eletricista = next((e for e in data if e.get("id") == user.get("id")), None)
        if eletricista:
            perms = allowed_to_edit(eletricista)
            return render_template(
                "dashboard.html",
                user=user,
                eletricista=eletricista,
                permissions=perms,
                is_expiring_soon=is_expiring_soon,
            )
        # Caso não exista o registro, exibe a mensagem padrão
        return render_template("dashboard.html", user=user)

    # For non‑electrician users render the same content as the list
    # page.  This replicates the behaviour of ``list_electricians``
    # within the dashboard so that the "Início" page contains the
    # collaborator list without requiring the user to navigate away.
    data = load_data()
    electricians: List[Dict] = data[:]
    # Apply search filter if a query string is provided.  The search
    # checks both the name and the matricula fields.
    query = request.args.get("q", "").strip().lower()
    if query:
        electricians = [
            e
            for e in electricians
            if query in e.get("nome", "").lower() or query in e.get("matricula", "").lower()
        ]
    electricians.sort(key=lambda x: x.get("nome", "").lower())
    # Generate expiry notifications as in list_electricians
    for e in electricians:
        hab = e.get("habilitacaoRede", {})
        val_nr10 = hab.get("validadeNR10") or hab.get("validade") or ""
        val_nr35 = hab.get("validadeNR35", "")
        if val_nr10 and is_expiring_soon(val_nr10):
            flash(f"Atenção: Validade NR‑10 de {e['nome']} vence em {val_nr10}.")
        if val_nr35 and is_expiring_soon(val_nr35):
            flash(f"Atenção: Validade NR‑35 de {e['nome']} vence em {val_nr35}.")
        if e.get("ave") and is_expiring_soon(e["ave"]):
            flash(f"Atenção: AVE de {e['nome']} vence em {e['ave']}.")
        if e.get("luvasClasse0") and is_expiring_soon(e["luvasClasse0"]):
            flash(f"Atenção: Luvas Classe 0 de {e['nome']} vencem em {e['luvasClasse0']}.")
        if e.get("luvasClasse2") and is_expiring_soon(e["luvasClasse2"]):
            flash(f"Atenção: Luvas Classe 2 de {e['nome']} vencem em {e['luvasClasse2']}.")
    return render_template(
        "list.html",
        user=user,
        electricians=electricians,
        is_expiring_soon=is_expiring_soon,
    )


@app.route("/register", methods=["GET", "POST"])
@login_required
def register() -> str:
    """
    Cadastra um novo eletricista ou colaborador.

    Somente usuários com o perfil de ``coordenacao`` podem acessar
    esta rota.  O formulário coleta informações pessoais (nome,
    matrícula, senha, tipo de colaborador), datas de validade e
    foto opcional.  Após o envio, o novo colaborador é salvo no
    arquivo JSON e um QR Code é gerado.  Depois de um cadastro bem
    sucedido o usuário retorna para a lista de colaboradores.
    """
    user = get_current_user()
    if user["type"] != "coordenacao":
        flash("Apenas a coordenação pode cadastrar novos colaboradores.")
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        form = request.form
        nome = form.get("nome", "").strip()
        matricula = form.get("matricula", "").strip()
        senha = form.get("senha", "").strip()
        tipo = form.get("tipo", "eletricista").strip()
        validade = form.get("validade", "").strip()
        data_emissao = form.get("dataEmissao", "").strip()
        assinatura_empregado = form.get("assinaturaEmpregado", "").strip()
        assinatura_responsavel = form.get("assinaturaResponsavel", "").strip()
        ave = form.get("ave", "").strip()
        luvas0 = form.get("luvasClasse0", "").strip()
        luvas2 = form.get("luvasClasse2", "").strip()

        # Verifica se matrícula já existe para evitar duplicidade
        data = load_data()
        if any(rec.get("matricula") == matricula for rec in data):
            flash("Uma matrícula idêntica já está cadastrada. Use uma matrícula diferente.")
            return redirect(url_for("register"))

        # Generate a unique identifier using the current timestamp
        eletricista_id = str(int(time.time() * 1000))
        foto_filename = ""
        # Handle file upload
        uploaded_file = request.files.get("foto")
        if uploaded_file and uploaded_file.filename:
            filename = secure_filename(uploaded_file.filename)
            # Prefix the filename with the id to avoid collisions
            name, ext = os.path.splitext(filename)
            foto_filename = f"{eletricista_id}{ext}"
            uploaded_file.save(os.path.join(PHOTO_DIR, foto_filename))

        # Recarrega dados, pois podem ter sido modificados desde a checagem de matrícula
        data = load_data()
        new_record = {
            "id": eletricista_id,
            "nome": nome,
            "matricula": matricula,
            "senha": senha,
            "tipo": tipo,
            "habilitacaoRede": {
                # Validade da NR‑10 é armazenada em ``validadeNR10`` e
                # duplicada em ``validade`` para compatibilidade
                "validadeNR10": validade,
                "validade": validade,
                "dataEmissao": data_emissao,
                "assinaturaEmpregado": assinatura_empregado,
                "assinaturaResponsavel": assinatura_responsavel,
            },
            # AVE (Autorização para Veículo) é subdividida em campos
            # específicos.  ``ave`` mantém a data de validade para
            # compatibilidade com versões anteriores.  Campos
            # adicionais armazenam o número, categoria e datas de
            # emissão/validade.
            "ave": ave,
            "aveNumero": "",
            "aveCategoria": "",
            "aveEmissao": "",
            "aveValidade": "",
            "luvasClasse0": luvas0,
            "luvasClasse2": luvas2,
            "foto": foto_filename,
        }
        # Persist the new record
        data.append(new_record)
        save_data(data)
        # Generate and attach QR code
        qr_path = generate_qr_code(eletricista_id)
        # Update record with QR path
        for rec in data:
            if rec["id"] == eletricista_id:
                rec["qr_code"] = qr_path
                break
        save_data(data)
        flash(f"Colaborador {nome} cadastrado com sucesso.")
        return redirect(url_for("list_electricians"))
    return render_template("register.html", user=user)


@app.route("/electricians")
@login_required
def list_electricians() -> str:
    """
    Exibe uma lista de colaboradores ou apenas o próprio usuário.

    Para usuários do tipo ``eletricista`` apenas seu próprio registro
    é mostrado.  Outros papéis podem visualizar todos os registros.  Cada
    item fornece ações para ver detalhes, editar e baixar o QR Code.
    """
    user = get_current_user()
    data = load_data()
    # Filtra lista dependendo do papel.  Eletricistas vêem apenas a si mesmos.
    if user["type"] == "eletricista":
        electricians = [e for e in data if e["id"] == user["id"]]
    else:
        electricians = data[:]
    # Pesquisa pelo nome ou matrícula se fornecido via query string
    query = request.args.get("q", "").strip().lower()
    if query:
        electricians = [
            e
            for e in electricians
            if query in e.get("nome", "").lower() or query in e.get("matricula", "").lower()
        ]
    # Ordena por nome
    electricians.sort(key=lambda x: x.get("nome", "").lower())
    # Gera notificações de vencimentos próximos
    for e in electricians:
        # Habilitação
        hab = e.get("habilitacaoRede", {})
        val_nr10 = hab.get("validadeNR10") or hab.get("validade") or ""
        val_nr35 = hab.get("validadeNR35", "")
        if val_nr10 and is_expiring_soon(val_nr10):
            flash(f"Atenção: Validade NR‑10 de {e['nome']} vence em {val_nr10}.")
        if val_nr35 and is_expiring_soon(val_nr35):
            flash(f"Atenção: Validade NR‑35 de {e['nome']} vence em {val_nr35}.")
        # AVE
        if e.get("ave") and is_expiring_soon(e["ave"]):
            flash(f"Atenção: AVE de {e['nome']} vence em {e['ave']}.")
        # Luvas
        if e.get("luvasClasse0") and is_expiring_soon(e["luvasClasse0"]):
            flash(f"Atenção: Luvas Classe 0 de {e['nome']} vencem em {e['luvasClasse0']}.")
        if e.get("luvasClasse2") and is_expiring_soon(e["luvasClasse2"]):
            flash(f"Atenção: Luvas Classe 2 de {e['nome']} vencem em {e['luvasClasse2']}.")
    return render_template(
        "list.html",
        user=user,
        electricians=electricians,
        is_expiring_soon=is_expiring_soon,
    )


@app.route("/electricians/<eletricista_id>")
@login_required
def view_electrician(eletricista_id: str) -> str:
    """Mostra uma visualização detalhada do registro de um colaborador."""
    user = get_current_user()
    data = load_data()
    eletricista = next((e for e in data if e["id"] == eletricista_id), None)
    if not eletricista:
        flash("Colaborador não encontrado.")
        return redirect(url_for("list_electricians"))
    permissions = allowed_to_edit(eletricista)
    return render_template(
        "view.html",
        user=user,
        eletricista=eletricista,
        permissions=permissions,
        is_expiring_soon=is_expiring_soon,
    )


@app.route("/electricians/<eletricista_id>/edit", methods=["GET", "POST"])
@login_required
def edit_electrician(eletricista_id: str) -> str:
    """
    Edita um colaborador existente.

    As permissões são verificadas para garantir que o usuário atual
    possa modificar o registro solicitado.  Coordenação possui
    controle total; supervisores e técnicos podem editar campos de
    datas; eletricistas podem alterar apenas sua própria foto e senha.
    Após salvar as alterações o usuário retorna à lista.
    """
    user = get_current_user()
    data = load_data()
    eletricista = next((e for e in data if e["id"] == eletricista_id), None)
    if not eletricista:
        flash("Colaborador não encontrado.")
        return redirect(url_for("list_electricians"))
    permissions = allowed_to_edit(eletricista)
    if request.method == "POST":
        form = request.form
        # Photo upload
        uploaded_file = request.files.get("foto")
        if uploaded_file and uploaded_file.filename and permissions["can_edit_self"]:
            filename = secure_filename(uploaded_file.filename)
            name, ext = os.path.splitext(filename)
            foto_filename = f"{eletricista_id}{ext}"
            uploaded_file.save(os.path.join(PHOTO_DIR, foto_filename))
            eletricista["foto"] = foto_filename
        # Update name and matricula only if manager
        if permissions["can_manage"]:
            eletricista["nome"] = form.get("nome", eletricista["nome"]).strip()
            eletricista["matricula"] = form.get("matricula", eletricista["matricula"]).strip()
            eletricista["tipo"] = form.get("tipo", eletricista.get("tipo", "eletricista")).strip()
        # Update password
        current_password = form.get("currentPassword", "").strip()
        new_password = form.get("newPassword", "").strip()
        confirm_password = form.get("confirmPassword", "").strip()
        if new_password:
            if not permissions["can_edit_self"]:
                flash("Você não tem permissão para alterar a senha.")
                return redirect(request.url)
            if current_password != eletricista.get("senha"):
                flash("Senha atual incorreta.")
                return redirect(request.url)
            if new_password != confirm_password:
                flash("A nova senha e a confirmação devem ser iguais.")
                return redirect(request.url)
            if len(new_password) < 4:
                flash("A nova senha deve ter pelo menos 4 caracteres.")
                return redirect(request.url)
            eletricista["senha"] = new_password
        # Update dates if allowed
        if permissions["can_edit_dates"] or permissions["can_manage"]:
            # Check if validity or emission date changed; if so clear responsible signature
            old_val = eletricista.get("habilitacaoRede", {}).get("validade", "")
            old_emissao = eletricista.get("habilitacaoRede", {}).get("dataEmissao", "")
            validade = form.get("validade", old_val).strip()
            data_emissao = form.get("dataEmissao", old_emissao).strip()
            assinatura_emp = form.get("assinaturaEmpregado", eletricista.get("habilitacaoRede", {}).get("assinaturaEmpregado", "")).strip()
            assinatura_resp = eletricista.get("habilitacaoRede", {}).get("assinaturaResponsavel", "")
            # If dates changed then clear responsible signature
            if (validade != old_val or data_emissao != old_emissao) and not permissions["can_manage"]:
                assinatura_resp = ""
            # Responsible can sign
            if permissions["can_edit_dates"]:
                assinatura_resp_form = form.get("assinaturaResponsavel", assinatura_resp).strip()
                if assinatura_resp_form:
                    assinatura_resp = assinatura_resp_form
            eletricista["habilitacaoRede"] = {
                "validade": validade,
                "dataEmissao": data_emissao,
                "assinaturaEmpregado": assinatura_emp,
                "assinaturaResponsavel": assinatura_resp,
            }
            # Other validity fields
            eletricista["ave"] = form.get("ave", eletricista.get("ave", "")).strip()
            eletricista["luvasClasse0"] = form.get("luvasClasse0", eletricista.get("luvasClasse0", "")).strip()
            eletricista["luvasClasse2"] = form.get("luvasClasse2", eletricista.get("luvasClasse2", "")).strip()
        # Save changes and regenerate QR if missing
        if not eletricista.get("qr_code"):
            eletricista["qr_code"] = generate_qr_code(eletricista_id)
        save_data(data)
        flash("Dados atualizados com sucesso.")
        return redirect(url_for("view_electrician", eletricista_id=eletricista_id))
    return render_template(
        "edit.html",
        user=user,
        eletricista=eletricista,
        permissions=permissions,
    )


@app.route("/download/<eletricista_id>")
@login_required
def download_qr(eletricista_id: str):
    """
    Disponibiliza a imagem do QR Code para download.

    Utiliza ``send_from_directory`` do Flask para enviar o arquivo
    localizado em ``static/qr-codes``.  Se o arquivo não existir o
    usuário é redirecionado com uma mensagem de erro.
    """
    data = load_data()
    eletricista = next((e for e in data if e["id"] == eletricista_id), None)
    if not eletricista or not eletricista.get("qr_code"):
        flash("QR Code não encontrado para este colaborador.")
        return redirect(url_for("list_electricians"))
    filename = os.path.basename(eletricista["qr_code"])
    return send_from_directory(QR_DIR, filename, as_attachment=True)

# ---------------------------------------------------------------------------
# Rota AVE
# ---------------------------------------------------------------------------

@app.route("/electricians/<eletricista_id>/ave", methods=["GET", "POST"])
@login_required
def ave_page(eletricista_id: str) -> str:
    """
    Exibe e permite editar informações da AVE (Autorização para Veículo).

    Esta página reproduz o cartão da AVE mostrado na imagem fornecida.
    Os campos auditáveis são: número da AVE, categoria, data de emissão
    e data de validade.  Apenas usuários com perfil de coordenação podem
    modificar essas informações.  Demais campos são exibidos como
    texto informativo.
    """
    user = get_current_user()
    data = load_data()
    eletricista = next((e for e in data if e["id"] == eletricista_id), None)
    if not eletricista:
        flash("Colaborador não encontrado.")
        return redirect(url_for("list_electricians"))
    # Determina se o usuário pode editar a AVE (somente coordenação)
    can_edit_ave = user.get("type") == "coordenacao"
    if request.method == "POST" and can_edit_ave:
        # Atualiza campos auditáveis
        ave_numero = request.form.get("aveNumero", eletricista.get("aveNumero", "")).strip()
        ave_categoria = request.form.get("aveCategoria", eletricista.get("aveCategoria", "")).strip()
        ave_emissao = request.form.get("aveEmissao", eletricista.get("aveEmissao", "")).strip()
        ave_validade = request.form.get("aveValidade", eletricista.get("aveValidade", "")).strip()
        eletricista["aveNumero"] = ave_numero
        eletricista["aveCategoria"] = ave_categoria
        eletricista["aveEmissao"] = ave_emissao
        eletricista["aveValidade"] = ave_validade
        # Mantém o campo ``ave`` como validade para compatibilidade
        eletricista["ave"] = ave_validade
        save_data(data)
        flash("Dados da AVE atualizados com sucesso.")
        return redirect(url_for("ave_page", eletricista_id=eletricista_id))
    return render_template(
        "ave.html",
        user=user,
        eletricista=eletricista,
        can_edit_ave=can_edit_ave,
    )


@app.route("/electricians/<eletricista_id>/authorization", methods=["GET", "POST"])
@login_required
def authorization(eletricista_id: str):
    """
    Exibe e permite editar o documento de autorização do eletricista.

    Quando acessado via GET o documento é renderizado com a maioria dos
    campos como texto estático.  A data de emissão, validade e
    assinaturas podem ser editadas de acordo com as permissões do
    usuário atual.  Em caso de POST os valores alterados são salvos
    de volta no registro correspondente e o usuário retorna para a
    mesma página.
    """
    user = get_current_user()
    data = load_data()
    eletricista = next((e for e in data if e["id"] == eletricista_id), None)
    if not eletricista:
        flash("Colaborador não encontrado.")
        return redirect(url_for("list_electricians"))
    hab = eletricista.get("habilitacaoRede", {})
    if request.method == "POST":
        # Apenas coordenação, supervisor ou técnico podem editar datas de
        # emissão e validades.  Electricistas não têm permissão para
        # alterar estas informações.
        if user["type"] in ("coordenacao", "supervisor", "tecnico"):
            # Recupera valores enviados ou mantém valores existentes.
            new_emissao = request.form.get("dataEmissao", hab.get("dataEmissao", "")).strip()
            new_validade_nr10 = request.form.get("validadeNR10", hab.get("validadeNR10", "")).strip()
            new_validade_nr35 = request.form.get("validadeNR35", hab.get("validadeNR35", "")).strip()
            # Atualiza campos na habilitação.
            hab["dataEmissao"] = new_emissao
            hab["validadeNR10"] = new_validade_nr10
            hab["validadeNR35"] = new_validade_nr35
            # Mantém o campo legado "validade" com o mesmo valor da NR‑10
            # para compatibilidade com páginas que ainda o referenciam.
            hab["validade"] = new_validade_nr10
        # Assinaturas
        if can_sign_employee(eletricista):
            assinatura_emp = request.form.get(
                "assinaturaEmpregado", hab.get("assinaturaEmpregado", "")
            ).strip()
            if assinatura_emp:
                hab["assinaturaEmpregado"] = assinatura_emp
        if can_sign_responsible(eletricista):
            assinatura_resp = request.form.get(
                "assinaturaResponsavel", hab.get("assinaturaResponsavel", "")
            ).strip()
            if assinatura_resp:
                hab["assinaturaResponsavel"] = assinatura_resp
        # Salva de volta
        eletricista["habilitacaoRede"] = hab
        save_data(data)
        flash("Autorização atualizada com sucesso.")
        return redirect(url_for("authorization", eletricista_id=eletricista_id))
    return render_template(
        "authorization.html",
        user=user,
        eletricista=eletricista,
        hab=hab,
        can_edit_dates=(user["type"] in ("coordenacao", "supervisor", "tecnico")),
        can_sign_employee=can_sign_employee(eletricista),
        can_sign_responsible=can_sign_responsible(eletricista),
        is_expiring_soon=is_expiring_soon,
    )


@app.route("/electricians/<eletricista_id>/delete", methods=["POST"])
@login_required
def delete_electrician(eletricista_id: str) -> str:
    """
    Remove definitivamente um colaborador do sistema.

    Somente usuários da coordenação podem executar esta ação.  Ao excluir
    um colaborador seus arquivos de QR code e foto são apagados e o
    registro é removido do JSON.
    """
    user = get_current_user()
    if user.get("type") != "coordenacao":
        flash("Você não tem permissão para excluir colaboradores.")
        return redirect(url_for("list_electricians"))
    data = load_data()
    eletricista = next((e for e in data if e.get("id") == eletricista_id), None)
    if not eletricista:
        flash("Colaborador não encontrado.")
        return redirect(url_for("list_electricians"))
    # Remove QR code file
    qr_rel = eletricista.get("qr_code")
    if qr_rel:
        qr_path = os.path.join(QR_DIR, os.path.basename(qr_rel))
        if os.path.exists(qr_path):
            try:
                os.remove(qr_path)
            except Exception:
                pass
    # Remove photo file
    if eletricista.get("foto"):
        photo_path = os.path.join(PHOTO_DIR, eletricista["foto"])
        if os.path.exists(photo_path):
            try:
                os.remove(photo_path)
            except Exception:
                pass
    # Remove record from data
    data = [e for e in data if e.get("id") != eletricista_id]
    save_data(data)
    flash("Colaborador excluído com sucesso.")
    return redirect(url_for("list_electricians"))


@app.route("/ficha/<eletricista_id>")
def ficha(eletricista_id: str) -> str:
    """
    Public page displaying a collaborator's information.

    This route is encoded into the QR codes generated by the system.  It
    does not require authentication, so it must never expose
    confidential data such as passwords.  Only public fields and
    validity statuses are displayed.  If the record is not found a
    simple message is shown.
    """
    data = load_data()
    eletricista = next((e for e in data if e["id"] == eletricista_id), None)
    if not eletricista:
        return render_template("ficha_not_found.html")
    return render_template(
        "ficha.html",
        eletricista=eletricista,
        is_expiring_soon=is_expiring_soon,
        datetime=datetime,
    )


@app.route("/static/photos/<filename>")
def uploaded_photo(filename: str):
    """Serve an uploaded photo from the photos directory."""
    return send_from_directory(PHOTO_DIR, filename)


# Entry point for running the application directly
if __name__ == "__main__":
    app.run(debug=True)