from ..models import PushSubscription, Usuario
from ..permissions import IsAdminOrUser, IsAdmin
from django.conf import settings
from pywebpush import webpush, WebPushException
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from concurrent.futures import ThreadPoolExecutor
from rest_framework import status
from pywebpush import webpush
import json

@api_view(['POST'])
@permission_classes([IsAdmin])
def reset_all_subscriptions(request):
    try:
        PushSubscription.objects.all().delete()
    except:
        return Response({"message": "Erro ao deletar subscriptions."}, status=500)

    return Response({"message": "Subscriptions removidas."}, status=status.HTTP_200_OK)

@api_view(['POST'])
@permission_classes([IsAdminOrUser])
def save_subscription(request):
    try:
        data = json.loads(request.body)
        user = Usuario.objects.get(id_usuario=data["id_usuario"])

        PushSubscription.objects.update_or_create(
            usuario=user,
            endpoint=data["endpoint"],
            defaults={
                "p256dh": data["keys"]["p256dh"],
                "auth": data["keys"]["auth"],
            }
        )
    except (KeyError, json.JSONDecodeError):
        return Response({"error": "Invalid subscription data"}, status=400)

    return Response({"status": "saved"}, status=status.HTTP_200_OK)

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
            vapid_claims={"sub": settings.VAPID_ADMIN_EMAIL},
        )
    except WebPushException as e:
        code = e.response.status_code if e.response is not None else None
        if code in (404, 410):
            return sub.id
        print(f"Push falhou ({code}) para sub {sub.id}: {e}")
    except Exception as e:
        print(f"Erro inesperado na sub {sub.id}: {e}")
    return None

def send_push(id_usuario, title, body, url="/"):
    send_push_broadcast([id_usuario], title, body, url)

def send_push_broadcast(user_ids, title, body, url="/"):
    subs = list(PushSubscription.objects.filter(usuario_id__in=user_ids))
    if not subs:
        return

    payload = json.dumps({"title": title, "body": body, "url": url})

    with ThreadPoolExecutor(max_workers=10) as pool:
        resultados = list(pool.map(lambda s: _enviar_para_subscription(s, payload), subs))

    # apaga as expiradas na thread principal (evita problemas de conexão do Django)
    expiradas = [r for r in resultados if r]
    if expiradas:
        PushSubscription.objects.filter(id__in=expiradas).delete()