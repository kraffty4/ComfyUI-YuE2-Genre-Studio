# YuE2 Genre Studio для ComfyUI

[English version](README.md)

Ноды поверх штатной поддержки [YuE2](https://github.com/multimodal-art-projection/YuE) в ComfyUI: выбираете жанр кнопкой и получаете в нём песню, партитуру или трек с нуля.

![Выбор жанра](docs/genre_picker.png)

## Что внутри

- **Genre Picker**: 509 жанров в 19 группах. У каждого свой стиль, темп и режим. Список лежит в `genres.json`: поправьте его и обновите страницу. Галочка ✓ стоит только у трёх жанров, которые мы проверили на слух на нескольких песнях, остальные считайте отправной точкой.
- **ABC Vocal → Ins**: переносит мелодию голоса в инструментальную партию, нота в ноту. Без этого YuE2 часто поёт, даже если поле с текстом пустое. Смена тональности, размера и темпа внутри партитуры сохраняется.
- **Lyrics**: если включён `instrumental`, в модель идут только теги секций (`[Verse]`, `[Chorus]`), то есть строение трека.
- **Score Source**: запись, файл `.abc` или сочинение с нуля. Считается только выбранная ветка.
- **Save Audio и Save ABC**: mp3, opus или flac, партитура сохраняется рядом с треком. В блоке `Save (YuE2)` есть небольшой плеер с последними треками.

Других наборов нод и пакетов Python не нужно.

## Установка

```
cd ComfyUI/custom_nodes
git clone https://github.com/kraffty4/ComfyUI-YuE2-Genre-Studio.git
```

Перезапустите ComfyUI и откройте `example_workflows/YuE2_cover.json`.

### Модели

| Файл | Папка | Откуда |
|---|---|---|
| `yue2_3b_bf16.safetensors` (7,8 ГБ) | `models/checkpoints` | [Comfy-Org/YuE2](https://huggingface.co/Comfy-Org/YuE2) |
| `sheetsage2_bf16.safetensors` (1,4 ГБ, только для каверов) | `models/audio_encoders` | [Comfy-Org/YuE2](https://huggingface.co/Comfy-Org/YuE2) |
| `ar_lora_inst_v3abc_comfyui.safetensors` (для инструменталов) | `models/loras` | [Mothersuperior](https://huggingface.co/Mothersuperior/YuE2-instrumental-cot-full-loras) |
| `nar_lora_joint_v9_comfyui.safetensors` (для инструменталов) | `models/loras` | [Mothersuperior](https://huggingface.co/Mothersuperior/yue2-mothersuperior-realaudio-tokenizer-v4) |

Лицензия весов **CC BY-NC 4.0**: только для некоммерческого использования. В наборе весов нет.

## Проверить без своей записи

Скопируйте `example_workflows/korobeiniki.abc` (народные «Коробейники») в `ComfyUI/input`, в строке **source** выберите `ABC`, в **score file** впишите полный путь к файлу, выберите жанр и запускайте.

## Полезно знать

- Для каверов берите режим `melody`: мелодия остаётся, а гармонию YuE2 строит заново под жанр. Обычно это звучит лучше, чем `full`.
- В своём стиле назовите инструмент, который ведёт мелодию, и опишите, как он играет. Слова `sparse` избегайте: модель бросает мелодию.
- Медленный жанр на длинной песне может упереться в предел 360 секунд, и конец обрежется.
- Кто какую строчку споёт в дуэте, дело случая. Пробуйте разные сиды.
- Проверено на Windows, RTX 5060 Ti 16 ГБ, ComfyUI 0.47.4.

Берите записи, на которые у вас есть права.

## Благодарности

[YuE2 и SheetSage2](https://github.com/multimodal-art-projection/YuE) сделали M-A-P и соавторы, файлы для ComfyUI собрали в Comfy-Org, лоры для инструменталов обучил Mothersuperior. Перенос мелодии сделан по методу из авторского скилла `yue2-music`. Иконки нарисовал Codex. Набор собрал Kraffty вместе с Claude.

Код: [MIT](LICENSE).
