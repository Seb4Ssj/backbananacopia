import os
import mercadopago
from transbank.webpay.webpay_plus.transaction import Transaction


class PaymentService:

    # -------------------------------------------------------------
    # 1. WEBPAY PLUS
    # -------------------------------------------------------------
    @staticmethod
    def _webpay_tx():
        return Transaction.build_for_integration(
            os.getenv("TRANSBANK_COMMERCE_CODE", "597055555532"),
            os.getenv(
                "TRANSBANK_API_KEY",
                "579B532A7440BB0C9079DED94D31EA1615BACEB56610332264630D42D0A36B1C",
            ),
        )

    @staticmethod
    def iniciar_webpay(orden_id: str, sesion_id: str, monto_clp: int):
        """Inicia transacción en Sandbox de Transbank (CLP)."""
        tx = PaymentService._webpay_tx()
        return_url = os.getenv(
            "TRANSBANK_RETURN_URL",
            "http://127.0.0.1:8002/api/v1/pagos/webpay/retorno/"
        )
        response = tx.create(
            buy_order=str(orden_id),
            session_id=str(sesion_id),
            amount=int(monto_clp),
            return_url=return_url
        )
        return {
            "metodo": "WEBPAY",
            "token": response.get("token"),
            "url_pago": response.get("url")
        }

    @staticmethod
    def confirmar_webpay(token_ws: str):
        """Confirma la transacción con el token de retorno."""
        tx = PaymentService._webpay_tx()
        response = tx.commit(token=token_ws)
        # response['response_code'] == 0 indica transacción aprobada
        return response

    @staticmethod
    def validar_webpay(resp: dict, orden_id: str, monto_esperado: int):
        """Valida la respuesta de Transbank contra la orden. Devuelve (ok, motivo)."""
        if resp.get("status") != "AUTHORIZED":
            return False, f"estado {resp.get('status')}"
        if resp.get("response_code") != 0:
            return False, f"codigo {resp.get('response_code')}"
        if str(resp.get("buy_order")) != str(orden_id):
            return False, "orden no coincide"
        if int(resp.get("amount", -1)) != int(monto_esperado):
            return False, "monto no coincide"
        return True, ""

    # -------------------------------------------------------------
    # 2. MERCADO PAGO
    # -------------------------------------------------------------
    @staticmethod
    def iniciar_mercadopago(orden_id: str, items: list, pagador_email: str):
        """Crea una preferencia de pago en Mercado Pago Sandbox."""
        access_token = os.getenv("MERCADOPAGO_ACCESS_TOKEN", "TEST-TOKEN")
        sdk = mercadopago.SDK(access_token)

        preference_data = {
            "items": items,
            "payer": {"email": pagador_email},
            "external_reference": str(orden_id),
            "back_urls": {
                "success": os.getenv("MERCADOPAGO_BACK_URL_SUCCESS"),
                "failure": os.getenv("MERCADOPAGO_BACK_URL_FAILURE"),
                "pending": os.getenv("MERCADOPAGO_BACK_URL_PENDING"),
            },
            "auto_return": "approved"
        }

        preference_response = sdk.preference().create(preference_data)
        preference = preference_response.get("response", {})
        return {
            "metodo": "MERCADOPAGO",
            "preference_id": preference.get("id"),
            "init_point_sandbox": preference.get("sandbox_init_point")
        }

    # -------------------------------------------------------------
    # 3. TRANSFERENCIA BANCARIA DIRECTA
    # -------------------------------------------------------------
    @staticmethod
    def obtener_datos_transferencia(orden_id: str, monto_clp: int):
        """Retorna instrucciones e información de cuenta para pago manual."""
        return {
            "metodo": "TRANSFERENCIA",
            "instrucciones": (
                f"Transfiera exactamente ${monto_clp:,} CLP e indique en el asunto/comentario "
                f"el número de orden: #{orden_id}."
            ),
            "cuenta": {
                "banco": os.getenv("TRANSFERENCIA_BANCO"),
                "tipo_cuenta": os.getenv("TRANSFERENCIA_TIPO_CUENTA"),
                "numero_cuenta": os.getenv("TRANSFERENCIA_NUMERO_CUENTA"),
                "titular": os.getenv("TRANSFERENCIA_TITULAR"),
                "rut": os.getenv("TRANSFERENCIA_RUT"),
                "email_comprobante": os.getenv("TRANSFERENCIA_EMAIL"),
            },
            "estado_pago": "PENDIENTE_COMPROBANTE"
        }