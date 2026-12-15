from celery import shared_task
from .views.subscription import send_push_broadcast

@shared_task
def send_push_broadcast_task(user_ids, title, body, url="/", categoria=None):
    send_push_broadcast(user_ids, title, body, url, categoria)