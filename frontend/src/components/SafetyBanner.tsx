export function SafetyBanner() {
  return (
    <section
      className="safety-banner"
      role="region"
      aria-label="Safety warning"
    >
      <p className="safety-banner__title">Safety Warning</p>
      <p className="safety-banner__text">
        Stay well away from fallen poles, dangling cables, or snapped wires. Do
        not touch wet metal poles or nearby water. For emergencies, call the
        KSEB helpline at{" "}
        <a className="safety-banner__phone" href="tel:1912">
          1912
        </a>{" "}
        immediately.
      </p>
      <p className="safety-banner__note">
        This web form is for reporting and decision support only. It does not
        replace KSEB emergency isolation or on-site inspection.
      </p>
    </section>
  );
}
