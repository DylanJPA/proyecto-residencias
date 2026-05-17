
def calculate_keyword_overlap(name1, name2):
    """
    Calcula si hay coincidencia de palabras clave significativas.
    Retorna True si comparten al menos una palabra significativa.
    ignora preposiciones y palabras genericas academicas.
    """
    # Palabras a ignorar (Stop words academicas)
    STOP_WORDS = {
        'DE', 'LA', 'EL', 'LOS', 'LAS', 'EN', 'Y', 'A', 'DEL', 'AL', 'POR', 'PARA',
        'I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII',
        'TALLER', 'LABORATORIO', 'SEMINARIO', 'FUNDAMENTOS', 'INTRODUCCION', 
        'TEMAS', 'SELECTOS', 'APLICACIONES', 'PRINCIPIOS', 'BASICO', 'AVANZADO',
        'GENERAL', 'INTEGRAL'
    }
    
    def tokenize(text):
        # Convertir a mayusculas y quitar caracteres no alfanumericos basicos
        tokens = re.findall(r'\w+', text.upper())
        # Filtrar
        return {t for t in tokens if t not in STOP_WORDS and len(t) > 2}

    set1 = tokenize(name1)
    set2 = tokenize(name2)
    
    # Interseccion
    common = set1.intersection(set2)
    
    return len(common) > 0
