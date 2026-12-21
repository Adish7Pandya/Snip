import json

import pika

from app.core.config import RABBITMQ_URL


def main():
    params = pika.URLParameters(RABBITMQ_URL)
    connection = pika.BlockingConnection(params)
    channel = connection.channel()
    channel.queue_declare(queue="test", durable=True)

    def on_message(ch, method, props, body):
        message = json.loads(body.decode())
        print("got:", message)
        ch.basic_ack(delivery_tag=method.delivery_tag)

    channel.basic_consume(queue="test", on_message_callback=on_message)
    print("waiting...")
    channel.start_consuming()


if __name__ == "__main__":
    main()
