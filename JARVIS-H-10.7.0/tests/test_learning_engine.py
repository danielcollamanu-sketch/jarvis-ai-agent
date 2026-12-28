import pytest

from core.learning import AdaptiveTrainer, LearningError


def test_manual_examples_retrieval_activation_and_export(tmp_path):
    trainer = AdaptiveTrainer(tmp_path / "learning.db")
    try:
        example = trainer.add_training_example(
            user_input="Explícame la fotosíntesis con palabras sencillas y un ejemplo.",
            ideal_output="La fotosíntesis es el proceso por el que una planta usa luz para fabricar alimento.",
            task_type="study",
        )
        context = trainer.training_context("Necesito una explicación sencilla de fotosíntesis con ejemplo.")
        assert "EJEMPLOS SUPERVISADOS" in context
        assert "La fotosíntesis" in context
        assert trainer.stats()["active_examples"] == 1
        jsonl, count = trainer.export_jsonl()
        assert count == 1 and '"role": "assistant"' in jsonl

        trainer.set_active(example["id"], False)
        assert trainer.training_context("explica fotosíntesis sencillo") == ""
        trainer.set_active(example["id"], True)
        assert trainer.delete(example["id"]) is True
        assert trainer.delete(example["id"]) is False
        assert trainer.integrity_check()["ok"] is True
    finally:
        trainer.close()


def test_feedback_corrections_are_prioritized_and_secrets_rejected(tmp_path):
    trainer = AdaptiveTrainer(tmp_path / "learning.db")
    try:
        low = trainer.record_feedback(
            session_id="s1", user_input="Resume el ciclo del agua", assistant_output="Respuesta incorrecta",
            rating=1,
        )
        assert trainer.training_context("resume el ciclo del agua") == ""
        fixed = trainer.record_feedback(
            session_id="s1", user_input="Resume el ciclo del agua", assistant_output="El agua desaparece.",
            rating=2, corrected_output="El agua se evapora, se condensa y cae como precipitación.",
        )
        context = trainer.training_context("Necesito un resumen del ciclo del agua")
        assert "El agua se evapora" in context
        assert trainer.stats()["corrected_examples"] == 1
        with pytest.raises(LearningError):
            trainer.add_training_example(user_input="password=super-secreto", ideal_output="No guardar")
        assert trainer.set_active(low["id"], False)["active"] is False
        assert trainer.delete(fixed["id"]) is True
    finally:
        trainer.close()


def test_trainer_validates_ratings_types_and_task_categories(tmp_path):
    trainer = AdaptiveTrainer(tmp_path / "learning.db")
    try:
        with pytest.raises(LearningError):
            trainer.record_feedback(session_id="s", user_input="pregunta", assistant_output="respuesta", rating=True)
        with pytest.raises(LearningError):
            trainer.add_training_example(user_input="pregunta", ideal_output="respuesta", task_type="shell")
        with pytest.raises(LearningError):
            trainer.record_feedback(session_id="s", user_input="pregunta", assistant_output="respuesta", rating=6)
    finally:
        trainer.close()


def test_training_set_has_a_hard_configured_cap(tmp_path):
    trainer = AdaptiveTrainer(tmp_path / "learning.db")
    try:
        trainer.max_examples = 1
        trainer.add_training_example(user_input="primera pregunta", ideal_output="primera respuesta")
        with pytest.raises(LearningError, match="límite"):
            trainer.add_training_example(user_input="segunda pregunta", ideal_output="segunda respuesta")
        assert trainer.stats()["total_examples"] == 1
    finally:
        trainer.close()
