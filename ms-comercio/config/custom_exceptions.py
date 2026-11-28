from datetime import datetime
from rest_framework.views import exception_handler
from rest_framework import status

def cc03_exception_handler(exc, context):
    response = exception_handler(exc, context)

    if response is not None:
        codigo_http = response.status_code
        codigos_error = {
            status.HTTP_400_BAD_REQUEST: "BAD_REQUEST",
            status.HTTP_401_UNAUTHORIZED: "UNAUTHORIZED",
            status.HTTP_403_FORBIDDEN: "FORBIDDEN",
            status.HTTP_404_NOT_FOUND: "NOT_FOUND",
            status.HTTP_405_METHOD_NOT_ALLOWED: "METHOD_NOT_ALLOWED",
            status.HTTP_500_INTERNAL_SERVER_ERROR: "INTERNAL_SERVER_ERROR",
        }
        
        error_code = codigos_error.get(codigo_http, f"ERROR_{codigo_http}")
        
        detalles = response.data
        if isinstance(detalles, dict) and "detail" in detalles:
            mensaje = str(detalles.pop("detail"))
        else:
            mensaje = "Error en la solicitud enviada."

        response.data = {
            "status": "error",
            "error_code": error_code,
            "message": mensaje,
            "details": detalles if detalles else None,
            "timestamp": datetime.utcnow().isoformat() + "Z"
        }

    return response