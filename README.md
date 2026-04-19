# Garaj Takip Platformu

Admin ve kullanıcı rolleri olan, web arayüzlü garaj aidat/borç takip uygulaması.

## Özellikler
- Admin ve user rol bazlı giriş
- Admin panelinden kullanıcı ekleme
- Manuel dönem borcu girişi (örn: Ocak 2026)
- Girilen borcun otomatik olarak tüm user hesaplarına yansıtılması
- Borç durumu yönetimi (ödendi/ödenmedi)
- Kullanıcı bazlı bildirimler

## Kurulum
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
flask --app app.py init-db
python app.py
```

## Varsayılan admin
- kullanıcı adı: `admin`
- şifre: `admin123`

> Üretimde `SECRET_KEY` ve admin şifresini mutlaka değiştirin.
