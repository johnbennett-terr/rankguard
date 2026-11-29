"use client";

import { useEffect, useState } from "react";

export default function PostBody({ body }) {
  const [text, setText] = useState("");

  useEffect(() => {
    setText(body);
  }, [body]);

  return <p>{text}</p>;
}
