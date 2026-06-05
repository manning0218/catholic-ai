from __future__ import annotations

import asyncio
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import grpc

from app.adapters.db.session import AsyncSessionLocal
from app.adapters.grpc.service import CatholicAiGrpcService, catholic_ai_pb2_grpc
from app.config.settings import settings


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        if self.path in {"/healthz", "/livez"}:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")
            return
        self.send_response(404)
        self.end_headers()

    def log_message(self, format, *args):  # noqa: A002
        return


def start_health_server() -> None:
    HTTPServer(("0.0.0.0", settings.health_port), HealthHandler).serve_forever()


async def serve() -> None:
    Thread(target=start_health_server, daemon=True).start()

    server = grpc.aio.server()
    catholic_ai_pb2_grpc.add_CatholicAiServiceServicer_to_server(
        CatholicAiGrpcService(AsyncSessionLocal),
        server,
    )
    listen_addr = f"[::]:{settings.grpc_port}"
    server.add_insecure_port(listen_addr)
    await server.start()
    print(f"Catholic AI gRPC server listening on {listen_addr}")
    await server.wait_for_termination()


if __name__ == "__main__":
    asyncio.run(serve())
