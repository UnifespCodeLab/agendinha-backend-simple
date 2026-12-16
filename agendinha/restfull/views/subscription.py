import json
from concurrent.futures import ThreadPoolExecutor
from django.conf import settings
from pywebpush import webpush, WebPushException
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from ..models import PushSubscription, Usuario
from ..permissions import IsAdminOrUser, IsAdmin

CATEGORIAS = {
    "agendamentos": "pref_agendamentos",
    "aparte": "pref_aparte",
}

def _id_do_corpo(request):
    """
    Retorna (id_usuario, erro). O id do corpo precisa ser o do usuário autenticado.
    Se o corpo não trouxer id_usuario, usa o do token.
    """
    autenticado = request.user.id_usuario
    informado = request.data.get("id_usuario", autenticado)
    try:
        informado = int(informado)
    except (TypeError, ValueError):
        return None, Response({"error": "id_usuario inválido."}, status=400)

    if informado != autenticado:
        return None, Response(
            {"error": "Você só pode gerenciar as suas próprias subscriptions."},
            status=status.HTTP_403_FORBIDDEN,
        )
    return informado, None

@api_view(['POST'])
@permission_classes([IsAdmin])
def reset_all_subscriptions(request):
    PushSubscription.objects.all().delete()
    return Response({"message": "Subscriptions removidas."}, status=status.HTTP_200_OK)

@api_view(['POST'])
@permission_classes([IsAdminOrUser])
def save_subscription(request):
    data = request.data

    id_usuario, erro = _id_do_corpo(request)
    if erro:
        return erro

    try:
        endpoint = data["endpoint"]
        defaults = {
            "usuario_id": id_usuario,
            "p256dh": data["p256dh"],
            "auth": data["auth"],
        }
    except KeyError:
        return Response({"error": "Dados da subscription inválidos."}, status=400)

    for campo in CATEGORIAS.values():
        if campo in data:
            defaults[campo] = bool(data[campo])

    PushSubscription.objects.update_or_create(endpoint=endpoint, defaults=defaults)
    return Response({"status": "saved"}, status=status.HTTP_200_OK)

@api_view(['PATCH'])
@permission_classes([IsAdminOrUser])
def update_subscription_preferences(request):
    data = request.data

    id_usuario, erro = _id_do_corpo(request)
    if erro:
        return erro

    endpoint = data.get("endpoint")
    if not endpoint:
        return Response({"error": "endpoint é obrigatório."}, status=400)

    campos = {c: bool(data[c]) for c in CATEGORIAS.values() if c in data}
    if not campos:
        return Response({"error": "Nenhuma preferência informada."}, status=400)

    atualizadas = PushSubscription.objects.filter(
        endpoint=endpoint, usuario_id=id_usuario
    ).update(**campos)

    if not atualizadas:
        return Response({"error": "Subscription não encontrada."}, status=404)
    return Response({"status": "updated"}, status=status.HTTP_200_OK)

@api_view(['DELETE'])
@permission_classes([IsAdminOrUser])
def delete_subscription(request):
    data = request.data

    id_usuario, erro = _id_do_corpo(request)
    if erro:
        return erro

    endpoint = data.get("endpoint")
    if not endpoint:
        return Response({"error": "endpoint é obrigatório."}, status=400)

    apagadas, _ = PushSubscription.objects.filter(
        endpoint=endpoint, usuario_id=id_usuario
    ).delete()
    return Response({"deleted": apagadas}, status=status.HTTP_200_OK)

def _enviar_para_subscription(sub, payload):
    """Envia para uma subscription. Retorna o id se ela estiver expirada, senão None."""
    try:
        webpush(
            subscription_info={
                "endpoint": sub.endpoint,
                "keys": {"p256dh": sub.p256dh, "auth": sub.auth},
            },
            data=payload,
            vapid_private_key=settings.VAPID_PRIVATE_KEY,
            vapid_claims={"sub": settings.VAPID_ADMIN_EMAIL},  # dict novo a cada envio
        )
    except WebPushException as e:
        code = e.response.status_code if e.response is not None else None
        if code in (404, 410):
            return sub.id
        print(f"Push falhou ({code}) para sub {sub.id}: {e}")
    except Exception as e:
        print(f"Erro inesperado na sub {sub.id}: {e}")
    return None


def send_push(id_usuario, title, body, url="/", categoria=None):
    send_push_broadcast([id_usuario], title, body, url, categoria)


def send_push_broadcast(user_ids, title, body, url="/", categoria=None):
    subs = PushSubscription.objects.filter(usuario_id__in=user_ids)

    if categoria:
        campo = CATEGORIAS[categoria]  # KeyError se a categoria for inválida (melhor falhar alto)
        subs = subs.filter(**{campo: True})

    subs = list(subs)
    if not subs:
        return

    payload = json.dumps({"title": title, "body": body, "url": url, "categoria": categoria})

    with ThreadPoolExecutor(max_workers=10) as pool:
        resultados = list(pool.map(lambda s: _enviar_para_subscription(s, payload), subs))

    expiradas = [r for r in resultados if r]
    if expiradas:
        PushSubscription.objects.filter(id__in=expiradas).delete()