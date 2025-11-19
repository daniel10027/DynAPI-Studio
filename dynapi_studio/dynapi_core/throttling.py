from rest_framework.throttling import SimpleRateThrottle


class DynAPIPerUserThrottle(SimpleRateThrottle):
    """
    Limite simple par utilisateur sur les endpoints dynapi.
    Exemple de config : 'dynapi': '1000/day'
    """
    scope = "dynapi"

    def get_cache_key(self, request, view):
        if not request.user or not request.user.is_authenticated:
            ident = self.get_ident(request)
        else:
            ident = str(request.user.pk)
        return self.cache_format % {"scope": self.scope, "ident": ident}
