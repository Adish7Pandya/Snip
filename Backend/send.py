from app.services.queue import publish_message

publish_message("test", {"text": "hello"})
print("sent")
