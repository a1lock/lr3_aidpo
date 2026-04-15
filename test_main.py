from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

# временное хранилище, чтобы передавать айдишник оценки и токен между тестами
temp_storage = {
    "auth_token": "",
    "created_grade_id": None
}

def test_app_health():
    # проверяем эндпоинт мониторинга
    res = client.get("/system/health")
    assert res.status_code == 200
    assert res.json()["app_status"] == "working"

def test_auth_success():
    # авторизуемся под преподом
    res = client.post("/token", data={"username": "teacher", "password": "123"})
    assert res.status_code == 200
    
    token = res.json().get("access_token")
    assert token is not None
    # сохраняем токен для следующих шагов
    temp_storage["auth_token"] = token

def test_auth_fail():
    # пробуем зайти с неправильными данными
    res = client.post("/token", data={"username": "student", "password": "111"})
    assert res.status_code == 400

def test_post_grade_no_token():
    # пробуем создать оценку без токена (должно выдать ошибку 401)
    payload = {"student_id": 1, "subject_id": 1, "value": 5, "is_absent": False}
    res = client.post("/grades/", json=payload)
    assert res.status_code == 401

def test_post_grade_with_token():
    # нормальное создание оценки
    headers = {"Authorization": f"Bearer {temp_storage['auth_token']}"}
    payload = {"student_id": 1, "subject_id": 2, "value": 4, "is_absent": False}
    
    res = client.post("/grades/", headers=headers, json=payload)
    assert res.status_code == 200
    
    resp_data = res.json()
    assert resp_data["value"] == 4
    
    # запоминаем id только что созданной оценки для апдейта и удаления
    temp_storage["created_grade_id"] = resp_data["id"]

def test_get_student_grades():
    # проверяем чтение (GET)
    res = client.get("/grades/1")
    assert res.status_code == 200
    assert type(res.json()) == list

def test_patch_grade():
    # обновляем созданную оценку (PATCH)
    g_id = temp_storage["created_grade_id"]
    headers = {"Authorization": f"Bearer {temp_storage['auth_token']}"}
    
    res = client.patch(f"/grades/{g_id}", headers=headers, json={"value": 5})
    assert res.status_code == 200
    assert res.json()["value"] == 5

def test_remove_grade():
    # чистим за собой (DELETE)
    g_id = temp_storage["created_grade_id"]
    headers = {"Authorization": f"Bearer {temp_storage['auth_token']}"}
    
    res = client.delete(f"/grades/{g_id}", headers=headers)
    assert res.status_code == 200