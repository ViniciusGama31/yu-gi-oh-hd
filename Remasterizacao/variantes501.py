"""Variações de paleta do disco USA que reutilizam as montagens do editor."""
# A função modifica a lista recebida. Uma segunda chamada sobre o resultado deve reconhecer
# as alternativas que já foram incluídas pela mesma chave de arquivo, posição, paleta e bits.
def completar(lista):
    def chave(e):
        return (e['archive'], e['offset'], e.get('clut_offset'), e['bpp'])
    # Entradas específicas e edições do usuário sempre têm preferência.
    existentes = {chave(e) for e in lista}
    # Percorra uma cópia da sequência inicial para que as alternativas acrescentadas nesta etapa
    # não sejam usadas como origem de novas variantes na mesma execução.
    for e in lista[:]:
        if e['archive'] != 'WA_MRG.MRG' or e['bpp'] != 4:
            continue
        pal = e.get('clut_offset')
        if (pal == 0xEE5A20 and e['words'] == 10 and e['rows'] == 48
                and 15587328 <= e['offset'] <= 15593576):
            # A segunda passagem das letras azuis só muda o bit STP.
            nova = dict(e, clut_offset=0xEE5B20)
            nova.pop('alias', None)
        elif (e['offset'] == 0x1033000 and pal in (0x103B040, 0x103B060)
              and e['words'] == 64 and e['rows'] == 256):
            # Após a conquista do Egito, imagem e cores são idênticas,
            # mas o jogo as busca no outro pacote do mapa.
            nova = dict(e, offset=0x1082000, clut_offset=pal + 0x4F000,
                        alias=f"campaign map strip (after), 4 bpp, palette at {pal + 0x4F000:#x}")
            nova.pop('grupo_hd', None)
            nova['fonte'] = e['file']
        else:
            continue
        if chave(nova) not in existentes:
            lista.append(nova)
            existentes.add(chave(nova))
    return lista

