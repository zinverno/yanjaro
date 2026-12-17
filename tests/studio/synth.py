"""Original, deterministic oscillator studies. No audio files or network required."""
from array import array
from math import exp, sin, tau
import sys
import wave

# title, artist, record, two inks, base Hz, beats/minute, gain
SONGS = [
    ('Линия воды', 'Северный сад', 'После дождя', '053945', 'baf1cc', 110, 82, .29),
    ('Полюс', 'Острова', 'Высота', '623838', 'ffb07a', 130, 116, .48),
    ('Ближе к солнцу', 'Лёгкие вещи', 'Открытый свет', '514531', 'efdb88', 147, 100, .32),
    ('Вдоль берега', 'Мира Лан', 'Море внутри', '183358', 'aecfea', 98, 76, .25),
    ('Спутники', 'Радиус', 'Ночная смена', '52253e', 'ffa99c', 123, 136, .54),
    ('До весны', 'Малые реки', 'Ветви', '153d35', 'd4e4ab', 165, 88, .33),
    ('Поворот', 'Лёгкие вещи', 'Открытый свет', '514531', 'efdb88', 110, 108, .46),
    ('Глубина резкости', 'Эхо гор', 'Тишина', '413942', 'd8c6b0', 146, 80, .30),
    ('На краю мая', 'Мира Лан', 'Море внутри', '183358', 'aecfea', 130, 98, .37),
    ('Течение', 'Северный сад', 'После дождя', '053945', 'baf1cc', 110, 80, .23),
    ('Орбита', 'Острова', 'Высота', '623838', 'ffb07a', 147, 112, .44),
    ('Долгий путь', 'Форма', 'Песок', '574132', 'e5916f', 110, 90, .28),
    ('Окна', 'Улица звёзд', 'Через город', '203943', '7be7e1', 98, 124, .47),
    ('Прибой', 'Мелкий лёд', 'Первые дни', '3b4b71', 'eaeaf0', 164, 87, .31),
    ('Пыльца', 'Ветер с юга', 'Июнь', '2b4924', 'f4de7a', 146, 84, .26),
    ('Так далеко', 'Периферия', 'Нить', '4d264d', 'fcd1b9', 165, 96, .41),
]
RATE = 16000


def write_clip(path, song):
    root, bpm, gain = song[-3:]
    # A two-bar loop, decaying bells above a sustained open fifth.
    size = int(RATE*60/bpm*8)
    data = array('h')
    for i in range(size):
        beat = i*8/size
        n = int(beat*2)
        f = (2, 3, 5, 6, 4, 3, 5, 3, 2, 3, 4, 5, 6, 5, 3, 2)[n]
        phase = tau*round(root*size/RATE/2)*2*i/size
        u = (beat*2)%1
        bell = sin(phase*f)*exp(-4*u)*min(1, u*45)
        bass = sin(phase)*(.28+.1*sin(tau*beat/8)) + .18*sin(phase*1.5)
        hit = exp(-9*(beat%1))*sin(tau*24*(beat%1))
        data.append(int(32767*gain*(bass+.42*bell+.45*hit)))
    if sys.byteorder == 'big':
        data.byteswap()
    with wave.open(str(path), 'wb') as stream:
        stream.setparams((1,2,RATE,0,'NONE','none'))
        stream.writeframes(data.tobytes()*10)
