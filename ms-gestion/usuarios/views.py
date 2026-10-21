from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status
from usuarios.models import Usuario
from usuarios.serializers import UsuarioSerializer

# 1. LISTAR Y CREAR (Lógica base de los Tutoriales 04 y 06)
@api_view(['GET', 'POST'])
def main_usuarios(request):
    if request.method == 'GET':
        # Filtra por state='Activo' y ordena igual que en el Tutorial 04
        usuario_listado = Usuario.objects.filter(state='Activo').order_by('nombre')
        serializer = UsuarioSerializer(usuario_listado, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    elif request.method == 'POST':
        # Valida con is_valid() y persiste con save() como en el Tutorial 06
        serializer = UsuarioSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

# 2. VER DETALLE (Lógica del Tutorial 05 - habilidad_ver)
@api_view(['GET'])
def usuario_ver(request, usuario_id):
    # Validación de existencia con .count() como en el Tutorial 05
    usuario_count = Usuario.objects.filter(pk=usuario_id).count()
    if usuario_count <= 0:
        return Response({'error': 'Hubo un error: registro no encontrado'}, status=status.HTTP_404_NOT_FOUND)
    
    usuario_data = Usuario.objects.get(pk=usuario_id)
    serializer = UsuarioSerializer(usuario_data)
    return Response(serializer.data, status=status.HTTP_200_OK)

# 3. ACTUALIZAR (Lógica del Tutorial 05 y 06)
@api_view(['GET', 'PUT', 'PATCH'])
def usuario_actualiza(request, usuario_id):
    usuario_count = Usuario.objects.filter(pk=usuario_id).count()
    if usuario_count <= 0:
        return Response({'error': 'Hubo un error: registro no encontrado'}, status=status.HTTP_404_NOT_FOUND)

    usuario_data = Usuario.objects.get(pk=usuario_id)

    if request.method == 'GET':
        serializer = UsuarioSerializer(usuario_data)
        return Response(serializer.data, status=status.HTTP_200_OK)

    serializer = UsuarioSerializer(usuario_data, data=request.data, partial=True)
    if serializer.is_valid():
        serializer.save()
        return Response({'mensaje': 'Usuario actualizado', 'data': serializer.data}, status=status.HTTP_200_OK)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

# 4. BLOQUEAR (Lógica del Tutorial 05 - habilidad_bloquea)
@api_view(['POST', 'PATCH', 'GET'])
def usuario_bloquea(request, usuario_id):
    usuario_count = Usuario.objects.filter(pk=usuario_id).count()
    if usuario_count <= 0:
        return Response({'error': 'Hubo un error: registro no encontrado'}, status=status.HTTP_404_NOT_FOUND)

    # Actualización lógica del campo 'state' sin eliminar de la base de datos
    Usuario.objects.filter(pk=usuario_id).update(state='Bloqueado')
    return Response({'mensaje': 'Usuario bloqueado correctamente'}, status=status.HTTP_200_OK)

# 5. ELIMINAR (Lógica del Tutorial 05 - habilidad_elimina)
@api_view(['DELETE', 'POST'])
def usuario_elimina(request, usuario_id):
    usuario_count = Usuario.objects.filter(pk=usuario_id).count()
    if usuario_count <= 0:
        return Response({'error': 'Hubo un error: registro no encontrado'}, status=status.HTTP_404_NOT_FOUND)

    Usuario.objects.filter(pk=usuario_id).delete()
    return Response({'mensaje': 'Usuario eliminado definitivamente'}, status=status.HTTP_200_OK)