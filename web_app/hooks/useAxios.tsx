import axios from 'axios'
import { Api } from '@/configs/api';
import { useMemo } from "react";

const useAxios = () => {
    const AxiosInstance = useMemo(() => {
        const instance = axios.create({
            baseURL: Api.BASE_API,
        });

        return instance;
    }, []);

    return AxiosInstance;
}

export default useAxios;
