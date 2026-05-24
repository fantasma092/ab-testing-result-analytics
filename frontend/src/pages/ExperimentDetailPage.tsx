import { useEffect, useState } from "react";
import {
  Alert,
  Button,
  Card,
  Col,
  Collapse,
  Descriptions,
  InputNumber,
  Row,
  Spin,
  Statistic,
  Table,
  Tag,
  Timeline,
  Tooltip,
  Typography,
  message,
} from "antd";
import {
  ArrowLeftOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
  ExperimentOutlined,
  InfoCircleOutlined,
  QuestionCircleOutlined,
} from "@ant-design/icons";
import { useNavigate, useParams } from "react-router-dom";
import createPlotlyComponent from "react-plotly.js/factory";
import Plotly from "plotly.js-dist-min";
import { getExperiment, getPreview } from "../api/experiments";
import { getAnalysis, runAnalysis } from "../api/analysis";
import { getCharts, type ChartsResponse } from "../api/visualization";
import type { AnalysisResponse, DataPreview, Experiment } from "../types";

const Plot = createPlotlyComponent(Plotly);

// ─── Helpers ────────────────────────────────────────────────

function fmt(n: number, digits = 4): string {
  if (Math.abs(n) < 0.0001 && n !== 0) return n.toExponential(2);
  return n.toFixed(digits);
}

function pct(n: number): string {
  return (n * 100).toFixed(1) + "%";
}

/** Label + tooltip icon */
function Tip({
  label,
  tip,
}: {
  label: string;
  tip: string;
}) {
  return (
    <span>
      {label}{" "}
      <Tooltip title={tip}>
        <QuestionCircleOutlined style={{ color: "#999", cursor: "help" }} />
      </Tooltip>
    </span>
  );
}

// ─── Stat Card with tooltip ─────────────────────────────────

function StatCard({
  title,
  tooltip: tip,
  value,
  suffix,
  color,
}: {
  title: string;
  tooltip: string;
  value: string | number;
  suffix?: string;
  color?: string;
}) {
  return (
    <Card size="small">
      <Statistic
        title={
          <Tip label={title} tip={tip} />
        }
        value={value}
        suffix={suffix}
        valueStyle={color ? { color } : undefined}
      />
    </Card>
  );
}

// ─── Test selection reasoning (decision tree) ───────────────

function TestDecisionTree({ data }: { data: AnalysisResponse }) {
  const diag = data.diagnostics;
  const sel = data.selected_test;
  const isBinary = diag.metric_type === "binary";

  const steps: { color: string; children: React.ReactNode }[] = [];

  // Step 1: metric type
  steps.push({
    color: "blue",
    children: (
      <>
        <strong>Шаг 1. Тип метрики:</strong>{" "}
        {isBinary ? (
          <Tag color="purple">Бинарная (0/1)</Tag>
        ) : (
          <Tag color="cyan">Непрерывная</Tag>
        )}
        <br />
        <Typography.Text type="secondary">
          {isBinary
            ? "Значения метрики — только 0 и 1 (конверсия). Используются тесты для пропорций."
            : "Значения метрики — числа с разным диапазоном. Используются тесты для средних."}
        </Typography.Text>
      </>
    ),
  });

  if (!isBinary) {
    // Step 2: normality
    const shapiroOk =
      (diag.shapiro_p_control ?? 0) > 0.05 &&
      (diag.shapiro_p_treatment ?? 0) > 0.05;
    steps.push({
      color: diag.is_normal ? "green" : "orange",
      children: (
        <>
          <strong>Шаг 2. Проверка нормальности</strong>{" "}
          <Tooltip title="Критерий Шапиро-Уилка проверяет, насколько распределение данных похоже на нормальное (колоколообразное). Если p > 0.05, гипотеза о нормальности не отвергается.">
            <QuestionCircleOutlined style={{ color: "#999" }} />
          </Tooltip>
          <br />
          Shapiro-Wilk: контроль p = {fmt(diag.shapiro_p_control ?? 0)}, тест p ={" "}
          {fmt(diag.shapiro_p_treatment ?? 0)}
          {diag.dagostino_p_control != null && (
            <>
              <br />
              D'Agostino: контроль p = {fmt(diag.dagostino_p_control)}, тест p ={" "}
              {fmt(diag.dagostino_p_treatment ?? 0)}
            </>
          )}
          <br />
          Вывод:{" "}
          {diag.is_normal ? (
            <Tag color="green">Нормальность подтверждена</Tag>
          ) : (
            <Tag color="orange">Нормальность не подтверждена</Tag>
          )}
          <br />
          <Typography.Text type="secondary">
            {diag.is_normal
              ? "Оба теста не отвергли нормальность (p > α). Можно использовать параметрические тесты."
              : "Хотя бы один тест отверг нормальность (p < α). Используем непараметрический критерий."}
          </Typography.Text>
        </>
      ),
    });

    // Step 3: variance (only if normal)
    if (diag.is_normal) {
      steps.push({
        color: diag.is_equal_variance ? "green" : "orange",
        children: (
          <>
            <strong>Шаг 3. Проверка равенства дисперсий</strong>{" "}
            <Tooltip title="Критерий Левене проверяет, одинаков ли разброс данных в обеих группах. Если дисперсии неравны, используется t-тест Уэлча вместо Стьюдента.">
              <QuestionCircleOutlined style={{ color: "#999" }} />
            </Tooltip>
            <br />
            Levene: p = {fmt(diag.levene_p ?? 0)}
            <br />
            Вывод:{" "}
            {diag.is_equal_variance ? (
              <Tag color="green">Дисперсии равны</Tag>
            ) : (
              <Tag color="orange">Дисперсии различаются</Tag>
            )}
            <br />
            <Typography.Text type="secondary">
              {diag.is_equal_variance
                ? "Levene p > α — дисперсии статистически равны. Применяется классический t-тест Стьюдента."
                : "Levene p < α — дисперсии значимо различаются. Применяется t-тест Уэлча, устойчивый к неравенству дисперсий."}
            </Typography.Text>
          </>
        ),
      });
    }
  } else {
    // Binary: sample size check
    const minN = Math.min(diag.n_control, diag.n_treatment);
    steps.push({
      color: "blue",
      children: (
        <>
          <strong>Шаг 2. Размер выборки:</strong> min(n₁, n₂) = {minN}
          <br />
          <Typography.Text type="secondary">
            {minN >= 30
              ? "Обе выборки ≥ 30 — достаточно для асимптотического Z-теста."
              : minN >= 20
                ? "Выборки среднего размера (20–29) — применяется χ² с поправкой."
                : minN >= 5
                  ? "Малые выборки (5–19) — используется точный тест Фишера."
                  : "Очень малые выборки (< 5) — используется тест Барнарда (мощнее Фишера для 2×2)."}
          </Typography.Text>
        </>
      ),
    });
  }

  // Final step: chosen test
  steps.push({
    color: "green",
    children: (
      <>
        <strong>Итог:</strong>{" "}
        <Tag color="blue" style={{ fontSize: 14, padding: "2px 10px" }}>
          {sel.display_name}
        </Tag>
        <br />
        <Typography.Text type="secondary">{sel.reason}</Typography.Text>
      </>
    ),
  });

  return (
    <Card
      size="small"
      title={
        <Tip
          label="Дерево выбора критерия"
          tip="Система автоматически проходит по дереву решений: определяет тип метрики, проверяет предпосылки (нормальность, дисперсии, размер выборки) и выбирает оптимальный статистический тест."
        />
      }
      style={{ marginBottom: 16 }}
    >
      <Timeline items={steps} />
    </Card>
  );
}

// ─── Analysis Results Panel ─────────────────────────────────

function AnalysisResultsPanel({ data }: { data: AnalysisResponse }) {
  const freq = data.frequentist;
  const bayes = data.bayesian;
  const diag = data.diagnostics;
  const boot = data.bootstrap;
  const ss = data.sample_size_recommendation;

  const sigColor = freq.is_significant ? "#3f8600" : "#cf1322";

  return (
    <div>
      {/* Recommendation */}
      <Alert
        type={freq.is_significant ? "success" : "info"}
        message={
          freq.is_significant
            ? "Значимое различие обнаружено"
            : "Значимое различие не обнаружено"
        }
        description={data.recommendation}
        showIcon
        style={{ marginBottom: 24 }}
      />

      {/* Key metrics */}
      <Row gutter={[16, 16]} style={{ marginBottom: 24 }}>
        <Col xs={12} md={6}>
          <StatCard
            title="p-value"
            tooltip="Вероятность получить такое же или более сильное различие, если на самом деле разницы нет (H₀ верна). Чем меньше p-value, тем сильнее доказательство различия. Обычно сравнивают с порогом α = 0.05."
            value={fmt(freq.p_value)}
            color={sigColor}
          />
        </Col>
        <Col xs={12} md={6}>
          <StatCard
            title={freq.effect_size_name}
            tooltip={
              freq.effect_size_name === "Cohen's d"
                ? "Размер эффекта по Коэну для непрерывных метрик. Показывает, на сколько стандартных отклонений различаются средние. < 0.2 — незначительный, 0.2–0.5 — малый, 0.5–0.8 — средний, > 0.8 — большой."
                : "Размер эффекта по Коэну (h) для пропорций. Показывает разницу между конверсиями. < 0.2 — незначительный, 0.2–0.5 — малый, 0.5–0.8 — средний, > 0.8 — большой."
            }
            value={fmt(freq.effect_size, 3)}
            suffix={`(${freq.effect_size_interpretation})`}
          />
        </Col>
        <Col xs={12} md={6}>
          <StatCard
            title="Мощность"
            tooltip="Вероятность обнаружить различие, если оно реально существует. При мощности < 80% есть высокий риск пропустить реальный эффект. Если мощность низкая — увеличьте выборку."
            value={pct(freq.power)}
            color={freq.power >= 0.8 ? "#3f8600" : "#cf1322"}
          />
        </Col>
        <Col xs={12} md={6}>
          <StatCard
            title="P(B > A)"
            tooltip="Байесовская вероятность того, что тестовая группа (B) лучше контрольной (A). В отличие от p-value, напрямую отвечает на вопрос «какова вероятность, что B лучше?». > 95% — высокая уверенность."
            value={pct(bayes.prob_b_better)}
            color={bayes.prob_b_better > 0.95 ? "#3f8600" : undefined}
          />
        </Col>
      </Row>

      {/* Decision tree */}
      <TestDecisionTree data={data} />

      {/* Detailed sections */}
      <Collapse
        defaultActiveKey={["freq", "bayes"]}
        style={{ marginBottom: 16 }}
        items={[
          {
            key: "freq",
            label: (
              <Tip
                label="Частотный анализ"
                tip="Классический подход к проверке гипотез. Проверяет, можно ли отвергнуть нулевую гипотезу (H₀: различий нет) при заданном уровне значимости α."
              />
            ),
            children: (
              <Descriptions column={2} size="small" bordered>
                <Descriptions.Item
                  label={
                    <Tip
                      label="Тест"
                      tip="Статистический критерий, автоматически выбранный системой на основе типа данных и результатов диагностики."
                    />
                  }
                >
                  {freq.test_display_name}
                </Descriptions.Item>
                <Descriptions.Item
                  label={
                    <Tip
                      label="Статистика"
                      tip="Числовое значение критерия (t, z, U, χ²). Чем больше абсолютное значение, тем сильнее различие между группами."
                    />
                  }
                >
                  {fmt(freq.statistic)}
                </Descriptions.Item>
                <Descriptions.Item
                  label={
                    <Tip
                      label="p-value"
                      tip="Вероятность ошибочно отвергнуть H₀. Если p < α, различие считается статистически значимым."
                    />
                  }
                >
                  <span style={{ fontWeight: "bold", color: sigColor }}>
                    {fmt(freq.p_value)}
                  </span>
                </Descriptions.Item>
                <Descriptions.Item
                  label={
                    <Tip
                      label="α (порог)"
                      tip="Уровень значимости — максимально допустимая вероятность ложного срабатывания (ошибка I рода). Стандарт: 0.05 (5%)."
                    />
                  }
                >
                  {freq.alpha}
                </Descriptions.Item>
                <Descriptions.Item
                  label={
                    <Tip
                      label="Значимость"
                      tip="Результат сравнения p-value с α. «Да» означает, что различие статистически подтверждено с заданной достоверностью."
                    />
                  }
                >
                  {freq.is_significant ? (
                    <Tag icon={<CheckCircleOutlined />} color="success">
                      Да (p &lt; α)
                    </Tag>
                  ) : (
                    <Tag icon={<CloseCircleOutlined />} color="error">
                      Нет (p &ge; α)
                    </Tag>
                  )}
                </Descriptions.Item>
                <Descriptions.Item
                  label={
                    <Tip
                      label="95% ДИ"
                      tip="Доверительный интервал для разницы между группами. С 95% вероятностью истинная разница лежит в этих пределах. Если интервал не содержит 0, различие значимо."
                    />
                  }
                >
                  [{fmt(freq.ci_lower)}, {fmt(freq.ci_upper)}]
                </Descriptions.Item>
                <Descriptions.Item
                  label={
                    <Tip
                      label="Среднее (контроль)"
                      tip={
                        diag.metric_type === "binary"
                          ? "Доля конверсий в контрольной группе (A)."
                          : "Среднее значение метрики в контрольной группе (A)."
                      }
                    />
                  }
                >
                  {diag.metric_type === "binary"
                    ? pct(freq.control_mean)
                    : fmt(freq.control_mean)}
                </Descriptions.Item>
                <Descriptions.Item
                  label={
                    <Tip
                      label="Среднее (тест)"
                      tip={
                        diag.metric_type === "binary"
                          ? "Доля конверсий в тестовой группе (B)."
                          : "Среднее значение метрики в тестовой группе (B)."
                      }
                    />
                  }
                >
                  {diag.metric_type === "binary"
                    ? pct(freq.treatment_mean)
                    : fmt(freq.treatment_mean)}
                </Descriptions.Item>
                <Descriptions.Item
                  label={
                    <Tip
                      label="Абс. разница"
                      tip="Абсолютная разница между средними: mean(B) - mean(A). Показывает величину эффекта в единицах метрики."
                    />
                  }
                >
                  {fmt(freq.absolute_difference)}
                </Descriptions.Item>
                <Descriptions.Item
                  label={
                    <Tip
                      label="Отн. разница"
                      tip="Относительная разница в процентах: (B - A) / A × 100%. Показывает, на сколько процентов тестовая группа отличается от контроля."
                    />
                  }
                >
                  {freq.relative_difference_pct > 0 ? "+" : ""}
                  {freq.relative_difference_pct.toFixed(1)}%
                </Descriptions.Item>
                <Descriptions.Item
                  label={
                    <Tip
                      label={freq.effect_size_name}
                      tip="Стандартизированный размер эффекта. Не зависит от размера выборки, позволяет сравнивать эксперименты между собой."
                    />
                  }
                >
                  {fmt(freq.effect_size, 3)} ({freq.effect_size_interpretation})
                </Descriptions.Item>
                <Descriptions.Item
                  label={
                    <Tip
                      label="Мощность"
                      tip="Post-hoc мощность теста: вероятность обнаружить эффект данного размера при текущих выборках. Рекомендуется ≥ 80%."
                    />
                  }
                >
                  <span
                    style={{
                      color: freq.power >= 0.8 ? "#3f8600" : "#cf1322",
                      fontWeight: "bold",
                    }}
                  >
                    {pct(freq.power)}
                  </span>
                </Descriptions.Item>
              </Descriptions>
            ),
          },
          {
            key: "bayes",
            label: (
              <Tip
                label="Байесовский анализ"
                tip="Альтернативный подход: вместо p-value вычисляет вероятности напрямую. Использует априорное распределение (неинформативное) и обновляет его данными эксперимента."
              />
            ),
            children: (
              <Descriptions column={2} size="small" bordered>
                <Descriptions.Item
                  label={
                    <Tip
                      label="P(B лучше A)"
                      tip="Апостериорная вероятность того, что метрика в тестовой группе лучше, чем в контрольной. В отличие от p-value, напрямую отвечает на бизнес-вопрос."
                    />
                  }
                >
                  <span
                    style={{
                      fontWeight: "bold",
                      fontSize: 16,
                      color:
                        bayes.prob_b_better > 0.95 ? "#3f8600" : undefined,
                    }}
                  >
                    {pct(bayes.prob_b_better)}
                  </span>
                </Descriptions.Item>
                <Descriptions.Item
                  label={
                    <Tip
                      label="Ожидаемый подъём"
                      tip="Средний относительный прирост метрики в тестовой группе по данным из апостериорного распределения."
                    />
                  }
                >
                  {bayes.expected_lift_pct > 0 ? "+" : ""}
                  {bayes.expected_lift_pct.toFixed(1)}%
                </Descriptions.Item>
                <Descriptions.Item
                  label={
                    <Tip
                      label="95% Credible Interval"
                      tip="Байесовский доверительный интервал (credible interval) — с вероятностью 95% истинная разница лежит в этих пределах. В отличие от частотного ДИ, допускает прямую вероятностную интерпретацию."
                    />
                  }
                >
                  [{fmt(bayes.credible_interval_lower)},{" "}
                  {fmt(bayes.credible_interval_upper)}]
                </Descriptions.Item>
                <Descriptions.Item
                  label={
                    <Tip
                      label="Риск (если B хуже)"
                      tip="Expected loss — средний проигрыш, если мы внедрим B, а он окажется хуже A. Чем ближе к нулю, тем безопаснее решение."
                    />
                  }
                >
                  {fmt(bayes.risk_b)}
                </Descriptions.Item>
              </Descriptions>
            ),
          },
          {
            key: "bootstrap",
            label: (
              <Tip
                label="Bootstrap (10 000 итераций)"
                tip="Метод перевыборки: из исходных данных случайно формируются 10 000 новых выборок, для каждой считается разница средних. Не требует предположений о распределении данных."
              />
            ),
            children: (
              <Descriptions column={2} size="small" bordered>
                <Descriptions.Item
                  label={
                    <Tip
                      label="Bootstrap ДИ"
                      tip="Перцентильный доверительный интервал из 10 000 bootstrap-выборок. Робастная альтернатива аналитическому ДИ."
                    />
                  }
                >
                  [{fmt(boot.bootstrap_ci_lower)},{" "}
                  {fmt(boot.bootstrap_ci_upper)}]
                </Descriptions.Item>
                <Descriptions.Item
                  label={
                    <Tip
                      label="Bootstrap p-value"
                      tip="Доля bootstrap-выборок, в которых разница оказалась по другую сторону от нуля (×2 для двустороннего теста). Непараметрическая оценка p-value."
                    />
                  }
                >
                  {fmt(boot.bootstrap_p_value)}
                </Descriptions.Item>
                <Descriptions.Item
                  label={
                    <Tip
                      label="Ср. разница (bootstrap)"
                      tip="Средняя разница mean(B) - mean(A) по всем 10 000 bootstrap-выборкам."
                    />
                  }
                >
                  {fmt(boot.bootstrap_mean_diff)}
                </Descriptions.Item>
              </Descriptions>
            ),
          },
          {
            key: "diagnostics",
            label: (
              <Tip
                label="Диагностика данных"
                tip="Предварительные проверки, которые система выполняет перед выбором теста: тип метрики, нормальность распределения, равенство дисперсий."
              />
            ),
            children: (
              <Descriptions column={2} size="small" bordered>
                <Descriptions.Item
                  label={
                    <Tip
                      label="Тип метрики"
                      tip="Бинарная: значения 0 и 1 (конверсия, клик). Непрерывная: числа с произвольным диапазоном (выручка, время)."
                    />
                  }
                >
                  <Tag>
                    {diag.metric_type === "binary"
                      ? "Бинарная"
                      : "Непрерывная"}
                  </Tag>
                </Descriptions.Item>
                <Descriptions.Item
                  label={
                    <Tip
                      label="Размер выборок"
                      tip="Количество наблюдений в каждой группе. Чем больше выборка, тем выше мощность теста и точнее оценки."
                    />
                  }
                >
                  n₁ = {diag.n_control}, n₂ = {diag.n_treatment}
                </Descriptions.Item>
                {diag.metric_type === "continuous" && (
                  <>
                    <Descriptions.Item
                      label={
                        <Tip
                          label="Shapiro-Wilk (контроль)"
                          tip="Тест Шапиро-Уилка проверяет нормальность распределения. Если p > α (обычно 0.05), гипотеза о нормальности не отвергается."
                        />
                      }
                    >
                      p ={" "}
                      {diag.shapiro_p_control != null
                        ? fmt(diag.shapiro_p_control)
                        : "—"}
                    </Descriptions.Item>
                    <Descriptions.Item
                      label={
                        <Tip
                          label="Shapiro-Wilk (тест)"
                          tip="Тест Шапиро-Уилка для тестовой группы. Если p < α, распределение значимо отличается от нормального."
                        />
                      }
                    >
                      p ={" "}
                      {diag.shapiro_p_treatment != null
                        ? fmt(diag.shapiro_p_treatment)
                        : "—"}
                    </Descriptions.Item>
                    <Descriptions.Item
                      label={
                        <Tip
                          label="Нормальность"
                          tip="Общий вывод о нормальности по результатам Shapiro-Wilk и D'Agostino. Оба теста должны пройти для обеих групп."
                        />
                      }
                    >
                      {diag.is_normal ? (
                        <Tag color="green">Подтверждена</Tag>
                      ) : (
                        <Tag color="orange">Не подтверждена</Tag>
                      )}
                    </Descriptions.Item>
                    <Descriptions.Item
                      label={
                        <Tip
                          label="Levene (дисперсии)"
                          tip="Критерий Левене проверяет равенство дисперсий (разброса данных). Если дисперсии неравны, используется t-тест Уэлча."
                        />
                      }
                    >
                      p ={" "}
                      {diag.levene_p != null ? fmt(diag.levene_p) : "—"}{" "}
                      {diag.is_equal_variance ? (
                        <Tag color="green">Равны</Tag>
                      ) : (
                        <Tag color="orange">Не равны</Tag>
                      )}
                    </Descriptions.Item>
                  </>
                )}
              </Descriptions>
            ),
          },
          {
            key: "sample_size",
            label: (
              <Tip
                label="Рекомендация по выборке"
                tip="Расчёт необходимого размера выборки для обнаружения эффекта данного размера с мощностью 80%. Используйте для планирования будущих экспериментов."
              />
            ),
            children: (
              <Descriptions column={2} size="small" bordered>
                <Descriptions.Item
                  label={
                    <Tip
                      label="Нужно на группу"
                      tip="Минимальное количество пользователей в каждой группе для обнаружения наблюдаемого эффекта с мощностью 80% при текущем α."
                    />
                  }
                >
                  {ss.required_per_group.toLocaleString("ru-RU")} пользователей
                </Descriptions.Item>
                <Descriptions.Item
                  label={
                    <Tip
                      label="MDE"
                      tip="Minimum Detectable Effect — минимальный размер эффекта, который тест способен обнаружить. Используется наблюдаемый размер эффекта (или 0.2 по умолчанию)."
                    />
                  }
                >
                  {fmt(ss.mde_used, 3)}
                </Descriptions.Item>
                <Descriptions.Item
                  label={
                    <Tip
                      label="α"
                      tip="Уровень значимости, при котором рассчитывался размер выборки."
                    />
                  }
                >
                  {ss.alpha}
                </Descriptions.Item>
                <Descriptions.Item
                  label={
                    <Tip
                      label="Целевая мощность"
                      tip="Желаемая вероятность обнаружения реального эффекта. Стандарт: 80%."
                    />
                  }
                >
                  {pct(ss.power)}
                </Descriptions.Item>
              </Descriptions>
            ),
          },
        ]}
      />
    </div>
  );
}

// ─── Main Page ──────────────────────────────────────────────

export default function ExperimentDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [experiment, setExperiment] = useState<Experiment | null>(null);
  const [preview, setPreview] = useState<DataPreview | null>(null);
  const [analysis, setAnalysis] = useState<AnalysisResponse | null>(null);
  const [charts, setCharts] = useState<ChartsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [analysisLoading, setAnalysisLoading] = useState(false);
  const [alpha, setAlpha] = useState(0.05);

  const loadCharts = (expId: number) => {
    getCharts(expId).then(setCharts).catch(() => {});
  };

  useEffect(() => {
    if (!id) return;
    const numId = Number(id);

    Promise.all([getExperiment(numId), getPreview(numId)])
      .then(([exp, prev]) => {
        setExperiment(exp);
        setPreview(prev);
        return getAnalysis(numId).catch(() => null);
      })
      .then((existingAnalysis) => {
        if (existingAnalysis) {
          setAnalysis(existingAnalysis);
          loadCharts(Number(id));
        }
      })
      .catch(() => message.error("Не удалось загрузить эксперимент"))
      .finally(() => setLoading(false));
  }, [id]);

  const handleRunAnalysis = async () => {
    if (!id) return;
    setAnalysisLoading(true);
    try {
      const result = await runAnalysis(Number(id), alpha);
      setAnalysis(result);
      message.success("Анализ выполнен!");
      loadCharts(Number(id));
    } catch {
      message.error("Ошибка при выполнении анализа");
    } finally {
      setAnalysisLoading(false);
    }
  };

  if (loading) {
    return (
      <div style={{ textAlign: "center", marginTop: 100 }}>
        <Spin size="large" />
      </div>
    );
  }

  if (!experiment) {
    return <Typography.Text>Эксперимент не найден</Typography.Text>;
  }

  const previewColumns = preview
    ? preview.columns.map((col) => ({
        title: col,
        dataIndex: col,
        key: col,
        ellipsis: true,
      }))
    : [];

  return (
    <div>
      <Button
        icon={<ArrowLeftOutlined />}
        onClick={() => navigate("/dashboard")}
        style={{ marginBottom: 16 }}
      >
        Назад
      </Button>

      <Typography.Title level={2}>{experiment.name}</Typography.Title>

      <Card title="Информация об эксперименте" style={{ marginBottom: 24 }}>
        <Descriptions column={2}>
          <Descriptions.Item label="Режим ввода">
            {experiment.input_mode === "csv" ? "CSV-файл" : "Ручной ввод"}
          </Descriptions.Item>
          <Descriptions.Item label="Метрика">
            {experiment.metric_name || "—"}
          </Descriptions.Item>
          {experiment.group_column && (
            <Descriptions.Item label="Колонка группы">
              {experiment.group_column}
            </Descriptions.Item>
          )}
          <Descriptions.Item label="Строк данных">
            {experiment.row_count ?? "—"}
          </Descriptions.Item>
          <Descriptions.Item label="Дата создания">
            {new Date(experiment.created_at).toLocaleString("ru-RU")}
          </Descriptions.Item>
          {experiment.description && (
            <Descriptions.Item label="Описание" span={2}>
              {experiment.description}
            </Descriptions.Item>
          )}
        </Descriptions>
      </Card>

      {/* Analysis section */}
      <Card
        title={
          <Tip
            label="Статистический анализ"
            tip="Система автоматически определяет тип метрики, проверяет предпосылки и выбирает оптимальный статистический тест. Результаты включают частотный, байесовский и bootstrap-анализ."
          />
        }
        style={{ marginBottom: 24 }}
        extra={
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <Tooltip title="Уровень значимости (α) — порог для отклонения нулевой гипотезы. Стандарт: 0.05 (5%). Уменьшение α снижает ложные срабатывания, но требует большую выборку.">
              <span style={{ cursor: "help" }}>
                α <InfoCircleOutlined style={{ color: "#999" }} /> =
              </span>
            </Tooltip>
            <InputNumber
              value={alpha}
              onChange={(v) => v && setAlpha(v)}
              min={0.001}
              max={0.5}
              step={0.01}
              size="small"
              style={{ width: 80 }}
            />
            <Button
              type="primary"
              icon={<ExperimentOutlined />}
              onClick={handleRunAnalysis}
              loading={analysisLoading}
            >
              {analysis ? "Перезапустить" : "Запустить анализ"}
            </Button>
          </div>
        }
      >
        {analysis ? (
          <AnalysisResultsPanel data={analysis} />
        ) : (
          <Typography.Text type="secondary">
            Нажмите «Запустить анализ» для выполнения статистических тестов.
            Система автоматически определит тип метрики и выберет подходящий
            критерий.
          </Typography.Text>
        )}
      </Card>

      {/* Charts */}
      {charts && (
        <Card
          title={
            <Tip
              label="Визуализации"
              tip="Интерактивные графики для наглядного представления результатов. Можно приближать, выделять области и скачивать."
            />
          }
          style={{ marginBottom: 24 }}
        >
          <Row gutter={[16, 16]}>
            <Col xs={24} lg={12}>
              <Card
                size="small"
                title={
                  <Tip
                    label="Распределение"
                    tip="Гистограмма и кривая плотности показывают, как распределены значения метрики в каждой группе. Позволяет визуально оценить различие и форму распределений."
                  />
                }
              >
                <Plot
                  data={charts.distribution.data}
                  layout={{ ...charts.distribution.layout, autosize: true }}
                  config={{ responsive: true, displayModeBar: false }}
                  style={{ width: "100%", height: 380 }}
                  useResizeHandler
                />
              </Card>
            </Col>

            {charts.boxplot && (
              <Col xs={24} lg={12}>
                <Card
                  size="small"
                  title={
                    <Tip
                      label="Диаграмма размаха"
                      tip="Box plot показывает медиану, квартили и выбросы. Ромб — среднее, усы — диапазон без выбросов. Позволяет быстро сравнить центр и разброс двух групп."
                    />
                  }
                >
                  <Plot
                    data={charts.boxplot.data}
                    layout={{ ...charts.boxplot.layout, autosize: true }}
                    config={{ responsive: true, displayModeBar: false }}
                    style={{ width: "100%", height: 380 }}
                    useResizeHandler
                  />
                </Card>
              </Col>
            )}

            <Col xs={24} lg={12}>
              <Card
                size="small"
                title={
                  <Tip
                    label="Доверительные интервалы"
                    tip="Сравнение трёх методов оценки разницы: частотный, bootstrap и байесовский. Пунктирная линия — нулевой эффект. Если интервал не пересекает 0, различие значимо."
                  />
                }
              >
                <Plot
                  data={charts.confidence_intervals.data}
                  layout={{ ...charts.confidence_intervals.layout, autosize: true }}
                  config={{ responsive: true, displayModeBar: false }}
                  style={{ width: "100%", height: 300 }}
                  useResizeHandler
                />
              </Card>
            </Col>

            <Col xs={24} lg={12}>
              <Card
                size="small"
                title={
                  <Tip
                    label="Кривая мощности"
                    tip="Показывает, как мощность теста растёт с увеличением выборки. Звезда — текущее положение. Пунктир — порог 80%. Если звезда ниже пунктира — нужно больше данных."
                  />
                }
              >
                <Plot
                  data={charts.power_curve.data}
                  layout={{ ...charts.power_curve.layout, autosize: true }}
                  config={{ responsive: true, displayModeBar: false }}
                  style={{ width: "100%", height: 380 }}
                  useResizeHandler
                />
              </Card>
            </Col>

            <Col xs={24}>
              <Card
                size="small"
                title={
                  <Tip
                    label="Апостериорное распределение разницы"
                    tip="Байесовское распределение вероятных значений разницы B − A. Жёлтая область — все возможные значения. Чем больше масса правее нуля, тем вероятнее что B лучше A."
                  />
                }
              >
                <Plot
                  data={charts.bayesian_posterior.data}
                  layout={{ ...charts.bayesian_posterior.layout, autosize: true }}
                  config={{ responsive: true, displayModeBar: false }}
                  style={{ width: "100%", height: 380 }}
                  useResizeHandler
                />
              </Card>
            </Col>
          </Row>
        </Card>
      )}

      {preview && (
        <Card title={`Превью данных (${preview.total_rows} строк)`}>
          <Table
            dataSource={preview.rows.map((row, i) => ({ ...row, _key: i }))}
            columns={previewColumns}
            rowKey="_key"
            size="small"
            pagination={{ pageSize: 10 }}
            scroll={{ x: true }}
          />
        </Card>
      )}
    </div>
  );
}
