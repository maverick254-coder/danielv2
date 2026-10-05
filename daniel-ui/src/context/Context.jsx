import {createContext, useState} from "react";
import runChat from "../config/gemini";

export const Context = createContext();

const ContextProvider = (props) => {

    const [input, setInput] = useState("");
    const [recentPrompt, setRecentPrompt] = useState("");
    const [prevPrompts, setPrevPrompts] = useState([]);
    const [showResult, setShowResult] = useState(false);
    const [loading, setLoading] = useState(false);
    const [streaming, setStreaming] = useState(false);
    const [resultData, setResultData] = useState("");

    const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

    const delayPara = async (words) => {
        setStreaming(true);
        let assembled = "";
        for (const nextWord of words) {
            await sleep(42);
            assembled += nextWord + " ";
            setResultData(assembled);
        }
        setStreaming(false);
    }

    const newChat = () => {
        setLoading(false);
        setShowResult(false);
    }

    const onSent = async (prompt) => {
        setResultData("");
        setLoading(true);
        setStreaming(false);
        setShowResult(true);
        const activePrompt = prompt !== undefined ? prompt : input.trim();
        if (!activePrompt) {
            setLoading(false);
            setShowResult(false);
            return;
        }
        let response;
        try {
            if (prompt !== undefined) {
                response = await runChat(activePrompt);
                setRecentPrompt(activePrompt);
            } else {
                setPrevPrompts(prev => [...prev, activePrompt]);
                setRecentPrompt(activePrompt);
                response = await runChat(activePrompt);
            }
        } catch (error) {
            response = `Daniel could not reach the configured model yet. Check your API key and environment, then retry. Technical detail: ${error.message}`;
        }

        setLoading(false);

        let responseArray = response.split("**");
        let newResponse = "";
        for (let i = 0; i < responseArray.length; i++) {
            if (i === 0 || i % 2 !== 1) {
                newResponse += responseArray[i];
            } else {
                newResponse += "<b>" + responseArray[i] + "</b>"
            }

        }
        let newResponse2 = newResponse.split("*").join("</br>");
        let newResponseArray = newResponse2.split(" ");
        await delayPara(newResponseArray);
        setInput("");
    }

    const contextValue = {
        prevPrompts,
        setPrevPrompts,
        onSent,
        recentPrompt,
        setRecentPrompt,
        showResult,
        loading,
        streaming,
        resultData,
        input,
        setInput,
        newChat
    }
    return (
        <Context.Provider value={contextValue}>
            {props.children}
        </Context.Provider>
    )
}

export default ContextProvider;
