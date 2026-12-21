function Card({ interactive = false, className = "", children, ...props }) {
  return (
    <div
      className={`snip-card ${interactive ? "snip-card-interactive" : ""} ${className}`}
      {...props}
    >
      {children}
    </div>
  );
}

export default Card;
