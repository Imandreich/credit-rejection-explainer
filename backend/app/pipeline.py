import asyncio, time
from uuid import uuid4
from sqlalchemy.orm import Session
from app.config import settings
from app.db import AuditRecord, json_dump, get_record
from app.adapters.scoring import get_scorer
from app.adapters.explainer import get_explainer
from app.services.policy import select_allowed, template_text
from app.services.validators import validate, audit
from app.errors import ScoringUnavailable, ScoringTimeout, LLMUnavailable

class Pipeline:
    async def run(self, applicant: dict, session_id: str, ip: str, db: Session, debug_scenario: str | None = None):
        started=time.perf_counter(); app_id=str(uuid4())
        record=AuditRecord(application_id=app_id,session_id=session_id,client_ip=ip,applicant_json=json_dump(applicant),decision="",shap_top_json="[]",allowed_factors_json="[]",police_verdicts_json="[]")
        db.add(record); db.commit()
        try:
            if debug_scenario == "scoring_down": raise ScoringUnavailable()
            scorer=get_scorer()
            try:
                result=await asyncio.wait_for(asyncio.to_thread(scorer.score,applicant),timeout=settings.scoring_timeout_sec)
            except asyncio.TimeoutError as exc: raise ScoringTimeout() from exc
            except ScoringUnavailable: raise
            except Exception as exc: raise ScoringUnavailable() from exc
            if debug_scenario == "approved":
                result.decision = "approved"
            elif debug_scenario in ("declined", "no_reasons", "police_reject", "llm_down"):
                result.decision = "declined"
            record.decision=result.decision; record.probability_default=result.probability_default
            record.shap_top_json=json_dump([x.__dict__ for x in result.shap_top])
            if result.decision=="approved":
                record.explanation_mode="approved"; record.explanation_text="Демонстрационная модель оценила риск как пониженный. Это не решение банка."
                record.latency_ms=int((time.perf_counter()-started)*1000); db.commit()
                return app_id,"approved",{"mode":"approved","text":"Демонстрационная модель оценила риск как пониженный. Это не решение банка.","factors":[],"retryable":False}
            factors=[] if debug_scenario == "no_reasons" else select_allowed(result.shap_top)
            record.allowed_factors_json=json_dump([x.__dict__ for x in factors])
            if not factors:
                record.explanation_mode="no_reasons"; record.explanation_text="Демонстрационная модель оценила риск как повышенный. Разрешённые факторы для пояснения недоступны."
                record.latency_ms=int((time.perf_counter()-started)*1000); db.commit()
                return app_id,"declined",{"mode":"no_reasons","text":record.explanation_text,"factors":[],"retryable":False}
            explainer=get_explainer(); deadline=time.monotonic()+settings.llm_stage_deadline_sec
            if debug_scenario == "llm_down":
                record.explanation_mode="unavailable"; record.explanation_text=None; record.llm_error="debug_llm_down"
                record.latency_ms=int((time.perf_counter()-started)*1000); db.commit()
                return app_id,"declined",{"mode":"unavailable","text":None,"factors":[{"code":x.code,"label":x.label} for x in factors],"retryable":True}
            verdicts=[]; last_error=None; generated=None; consistency=0.0
            max_tries=1+settings.police_max_regenerations
            for attempt in range(max_tries):
                try:
                    remaining=min(settings.gigachat_timeout_sec,deadline-time.monotonic())
                    if remaining<=0: raise LLMUnavailable("LLM deadline exceeded")
                    generated=await asyncio.wait_for(explainer.explain(factors),timeout=remaining)
                    verdict=validate(generated,factors)
                    if debug_scenario == "police_reject":
                        from app.services.validators import ValidationVerdict
                        verdict=ValidationVerdict(False,["debug_forced_rejection"])
                    verdicts.append({"passed":verdict.passed,"violations":verdict.violations})
                    if not verdict.passed: continue
                    consistency=audit(generated,result.shap_top,factors).consistency
                    if consistency>=0.8:
                        record.explanation_mode="generated"; record.explanation_text=generated; record.consistency=consistency
                        record.llm_attempts=attempt+1; record.police_verdicts_json=json_dump(verdicts)
                        record.latency_ms=int((time.perf_counter()-started)*1000); db.commit()
                        return app_id,"declined",{"mode":"generated","text":generated,"factors":[{"code":x.code,"label":x.label} for x in factors],"retryable":False}
                    break
                except LLMUnavailable as exc:
                    last_error=type(exc).__name__; break
                except Exception as exc:
                    last_error=type(exc).__name__; break
            record.llm_attempts=len(verdicts) if verdicts else (1 if last_error else 0)
            record.llm_error=last_error; record.police_verdicts_json=json_dump(verdicts); record.consistency=consistency
            if last_error:
                record.explanation_mode="unavailable"; record.explanation_text=None
                record.latency_ms=int((time.perf_counter()-started)*1000); db.commit()
                return app_id,"declined",{"mode":"unavailable","text":None,"factors":[{"code":x.code,"label":x.label} for x in factors],"retryable":True}
            fallback=template_text(factors); record.explanation_mode="template"; record.explanation_text=fallback
            record.latency_ms=int((time.perf_counter()-started)*1000); db.commit()
            return app_id,"declined",{"mode":"template","text":fallback,"factors":[{"code":x.code,"label":x.label} for x in factors],"retryable":False}
        except Exception:
            db.rollback()
            # Keep failures non-sensitive; API layer maps exception to stable error response.
            raise

    async def retry_explanation(self, application_id: str, db: Session):
        record=get_record(db,application_id)
        if not record: return None
        if record.decision!="declined" or record.explanation_mode!="unavailable":
            return {"application_id":application_id,"decision":"declined","explanation":{"mode":record.explanation_mode,"text":record.explanation_text,"factors":self._factor_out(record.allowed_factors_json),"retryable":False}}
        import json
        raw=json.loads(record.allowed_factors_json or "[]")
        from app.services.policy import AllowedFactor
        factors=[AllowedFactor(**x) for x in raw]
        try:
            text=await asyncio.wait_for(get_explainer().explain(factors),timeout=settings.llm_stage_deadline_sec)
            verdict=validate(text,factors)
            if not verdict.passed: raise LLMUnavailable("Safety filter rejected response")
            # SHAP is retained in audit only; reconstruct internal records for consistency check.
            shap=[type("F",(),x)() for x in json.loads(record.shap_top_json or "[]")]
            consistency=audit(text,shap,factors).consistency
            if consistency<0.8: raise LLMUnavailable("Consistency below threshold")
            mode="generated"; retryable=False
        except Exception:
            mode="unavailable"; text=None; retryable=True
        record.explanation_mode=mode; record.explanation_text=text; record.llm_attempts+=1; db.commit()
        return {"application_id":application_id,"decision":"declined","explanation":{"mode":mode,"text":text,"factors":[{"code":x.code,"label":x.label} for x in factors],"retryable":retryable}}

    @staticmethod
    def _factor_out(raw):
        import json
        try: return [{"code":x["code"],"label":x["label"]} for x in json.loads(raw or "[]")]
        except Exception: return []

pipeline=Pipeline()
