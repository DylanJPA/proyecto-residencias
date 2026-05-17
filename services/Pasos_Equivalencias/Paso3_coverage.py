
def calculate_coverage_score(text_source, text_dest):
    """
    Calcula qué tanto del vector Destino está cubierto por el origen.
    No penaliza si el origen tiene información extra.
    Formula: (A . B) / |B|^2  -> Proyección de A sobre B normalizada? 
    Mejor: (A . B) / (|A_intersect| * |B|) ?
    
    Vamos por Asymmetric Cosine Proxy:
    Sim = (Sum(min(v1[x], v2[x]) for x in intersection)) / Sum(v2[x])
    Esto mide qué porcentaje de las palabras del destino estann presentes en el origen.
    """
    if not text_source or not text_dest:
        return 0.0

    def get_tokens(text):
        return re.findall(r'\w{4,}', text.lower()) 

    tokens_src = get_tokens(text_source)
    tokens_dest = get_tokens(text_dest)

    if not tokens_src or not tokens_dest:
        return 0.0

    vec_src = Counter(tokens_src)
    vec_dest = Counter(tokens_dest) # Target

    intersection = set(vec_src.keys()) & set(vec_dest.keys())
    
    # "Overlap Score": Suma de frecuencias coincidentes (min) / Suma total freq destino
    # Si Dest tiene "Hola(2), Mundo(1)" -> Total 3.
    # Src tiene "Hola(5), Gato(10)" -> Coincide Hola(min(5,2)=2). 
    # Score = 2/3 = 66%.
    
    matched_weight = sum([min(vec_src[x], vec_dest[x]) for x in intersection])
    total_dest_weight = sum(vec_dest.values())
    
    if total_dest_weight == 0:
        return 0.0
        
    return (matched_weight / total_dest_weight) * 100.0
