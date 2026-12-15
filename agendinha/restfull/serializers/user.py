from rest_framework import serializers
from ..models import Usuario
from ..utils import is_number
from .guardian import GuardianSerializer

# ============================================================================
# SERIALIZERS DE USUÁRIOS
# ============================================================================
class CleanImageField(serializers.ImageField):
    imagem = serializers.ImageField(use_url=True)

class UserRegisterSerializer(serializers.Serializer):
    """
    Serializer para registro de usuário comum
    Migrado de: UserRegisterRequestDTO
    """
    telefone = serializers.CharField(max_length=12)
    email = serializers.EmailField()
    senha = serializers.CharField(write_only=True, style={'input_type': 'password'})

class UserLoginSerializer(serializers.Serializer):
    """
    Serializer para login
    Migrado de: UserLoginRequestDTO
    """
    email = serializers.EmailField()
    senha = serializers.CharField(write_only=True, style={'input_type': 'password'})

class UserGoogleLoginSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=2048)

class UserLoginResponseSerializer(serializers.Serializer):
    """
    Serializer para resposta de login
    Migrado de: UserLoginResponseDTO
    """
    nome = serializers.CharField()
    token = serializers.CharField()

class UserRequestNewPasswordSerializer(serializers.Serializer):
    email = serializers.EmailField()

class UserUpdateSerializer(serializers.Serializer):
    """
    Serializer para atualização de usuário
    Migrado de: UserUpdateRequestDTO
    """
    nome = serializers.CharField(max_length=255, required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    nome_completo_paciente = serializers.CharField(max_length=255, required=False, allow_blank=True)

class UserUpdatePasswordSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    senha_atual = serializers.CharField(
        required=False, 
        allow_null=True, 
        allow_blank=True,
        write_only=True, 
        style={'input_type': 'password'}
    )
    senha_nova = serializers.CharField(write_only=True, style={'input_type': 'password'})

class UserIdentifierSerializer(serializers.Serializer):
    identifier = serializers.CharField()

    def validate_identifier(self, value):
        value = value.strip()
        if is_number(value):
            try:
                user = Usuario.objects.get(id_usuario=int(value))
            except Usuario.DoesNotExist:
                raise serializers.ValidationError(
                    "Usuário não encontrado."
                )
        else:
            try:
                user = Usuario.objects.get(email=value)
            except Usuario.DoesNotExist:
                raise serializers.ValidationError(
                    "Usuário não encontrado."
                )

        self.user = user
        return value

class UserSerializer(serializers.ModelSerializer):
    """
    Serializer completo de usuário
    Migrado de: UserDTO
    """
    id_usuario = serializers.IntegerField(read_only=True)
    foto_perfil = serializers.SerializerMethodField()
    responsavel = GuardianSerializer(read_only=True)
    google_conectado = serializers.SerializerMethodField()

    def get_foto_perfil(self, obj):
        if obj.foto_perfil:
            request = self.context.get('request')
            return request.build_absolute_uri(obj.foto_perfil.url)
        return None

    def get_google_conectado(self, obj) -> bool:
        return bool(obj.google_refresh_token)
    
    class Meta:
        model = Usuario
        fields = [
            'id_usuario', 
            'nome', 
            'email', 
            'cadastro_confirmado', 
            'role', 
            'responsavel', 
            'foto_perfil', 
            'google_conectado',
        ]
        read_only_fields = ['id_usuario', 'cadastro_confirmado', 'role', 'responsavel']